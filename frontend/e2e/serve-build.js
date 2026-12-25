// Serves the production build. No dependencies, no backend, no AI provider.
//
//   node e2e/serve-build.js                    browser tests: /api answers 503 unless a test intercepts it
//   node e2e/serve-build.js --mock --port=4180 local preview: /api answers with labelled synthetic responses
//                                              (Smart Dictation included; see DICTATION_SCENARIOS)
const http = require("http");
const fs = require("fs");
const path = require("path");

const arg = (name) => process.argv.find((a) => a.startsWith(`--${name}`));
const MOCK = Boolean(arg("mock"));
const PORT = Number((arg("port") || "").split("=")[1] || process.env.E2E_PORT || 4173);
const ROOT = path.resolve(__dirname, "..", "build");
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".ico": "image/x-icon",
  ".map": "application/json",
};

if (!fs.existsSync(path.join(ROOT, "index.html"))) {
  console.error("frontend/build is missing. Run `npm run build` first.");
  process.exit(1);
}

// Pages are served with the headers a deployment sends (vercel.json), so the tests run under the same
// Content-Security-Policy. A build whose inline scripts the policy does not list is not served at all.
const security = require("./security-headers");
const config = JSON.parse(fs.readFileSync(path.resolve(__dirname, "../../vercel.json"), "utf8"));
const policyProblems = security.problems(ROOT, config);
if (policyProblems.length) {
  console.error(`The build does not match the security headers in vercel.json:\n  ${policyProblems.join("\n  ")}`);
  process.exit(1);
}

const PAGE_HEADERS = security.pageHeaders(config);

function json(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

// Smart Dictation scenarios for the preview, chosen with ?mock-dictation=<name> on the page URL
// (read from the Referer header, so the app itself contains no preview switches):
//   correction (default), ambiguous, hindi, hinglish, long, refinement, empty, failure, timeout, slow,
//   cleanup review (Phase 4C): filler, correction, term, ambiguous, conflict, multiple, loss,
//   condition (Stage 2: a correction that also drops a condition, which asks for a second confirmation),
//   hinglish-correction, hindi, risky (a cleaned text that must not be offered), cleanup-fail,
//   stageA2-replay (alias stageA2): a replay of the recorded Stage A live results, the transcript
//   from gpt-transcribe ("No, wait" lost) and the cleanup from claude-fable-5-2, unchanged
const DICTATION_SCENARIOS = new Set([
  "correction", "ambiguous", "hindi", "hinglish", "long", "refinement", "empty", "failure", "timeout", "slow",
  "filler", "term", "conflict", "multiple", "loss", "condition", "hinglish-correction", "risky", "cleanup-fail", "stageA2", "stageA2-replay",
]);
// Provider-labelled, because the app itself now uses OpenAI for cleanup (Phase 3): the replayed cleanup
// is historical Anthropic output and must not read as an OpenAI result.
const REPLAY_LABEL = "[Replay of a recorded live result, Stage A, 16 Dec 2026: transcript by OpenAI gpt-transcribe. No AI service is called.]";
const CLEANUP_REPLAY_LABEL = "[Replay of a historical Anthropic result, Stage A, 16 Dec 2026: cleanup by claude-fable-5-2, before the OpenAI migration. No AI service is called.]";
const isReplay = (scenario) => scenario === "stageA2" || scenario === "stageA2-replay";
const MAX_AUDIO_BYTES = 3000000;

function dictationScenario(req) {
  try {
    const wanted = new URL(req.headers.referer || "http://x/").searchParams.get("mock-dictation");
    return DICTATION_SCENARIOS.has(wanted) ? wanted : "correction";
  } catch {
    return "correction";
  }
}

// The uploaded audio is counted and discarded; nothing is stored or transcribed.
function mockTranscribe(req, res) {
  const mocks = require("./mocks");
  const scenario = dictationScenario(req);
  let bytes = 0;
  let tooLarge = false;
  req.on("data", (chunk) => {
    bytes += chunk.length;
    if (bytes > MAX_AUDIO_BYTES) tooLarge = true;
  });
  req.on("end", () => {
    if (tooLarge) return json(res, 413, { detail: "The recording is too large to transcribe (the limit is 3 MB). Record a shorter clip." });
    if (!bytes) return json(res, 400, { detail: "The recording is empty. Record again and speak after the timer starts." });
    const delay = { timeout: 3000, slow: 6000 }[scenario] || 1200;
    setTimeout(() => {
      if (scenario === "empty") return json(res, 422, { detail: "No speech was recognised in the recording. Check your microphone and try again." });
      if (scenario === "failure") return json(res, 502, { detail: "The transcription service had a problem. Please try again." });
      if (scenario === "timeout") return json(res, 504, { detail: "Transcription took too long. Please try again." });
      if (isReplay(scenario)) {
        // The words were produced by live speech recognition, so the recorded flag (mock: false) is
        // kept; the label line in the text marks this as a replay.
        const recorded = mocks.stageALive.transcription.response;
        return json(res, 200, { ...recorded, transcript: `${REPLAY_LABEL}\n${recorded.transcript}` });
      }
      const key = mocks.TRANSCRIPTS[scenario] ? scenario : "correction";
      const transcript = `[Preview mock] ${mocks.TRANSCRIPTS[key]}`;
      return json(res, 200, { transcript, language: "auto", detected_languages: [], mock: true });
    }, delay);
  });
}

function mockCleanup(req, res, body) {
  const mocks = require("./mocks");
  const scenario = dictationScenario(req);
  setTimeout(() => {
    if (scenario === "cleanup-fail") {
      return json(res, 502, { detail: "Transcript cleanup returned an unexpected response. Your original transcript is unchanged." });
    }
    if (isReplay(scenario)) {
      // The recorded claude-fable-5-2 response, unchanged apart from the provider-labelled replay line.
      const recorded = mocks.stageALive.cleanup.response;
      return json(res, 200, { ...recorded, cleaned_transcript: `${CLEANUP_REPLAY_LABEL}\n${recorded.cleaned_transcript}` });
    }
    const transcript = typeof body.transcript === "string" ? body.transcript : "";
    const prefix = transcript.startsWith("[Preview mock]") ? "[Preview mock] " : "";
    if (scenario === "risky") {
      return json(res, 200, { ...mocks.cleanupRisky, cleaned_transcript: prefix + mocks.cleanupRisky.cleaned_transcript, mock: true });
    }
    const spec = mocks.CLEANUPS[scenario === "hinglish-correction" ? "hinglish" : scenario];
    // Other scenarios, and a transcript the user edited first: nothing to tidy.
    const edited = transcript !== prefix + mocks.TRANSCRIPTS[scenario];
    return json(res, 200, mocks.cleanupAnswer(transcript, spec && !edited ? spec : { cleaned: transcript.slice(prefix.length) }, { prefix, mock: true }));
  }, 1200);
}

// Preview only: synthetic responses. Conversation replies carry mock: true, so the interface
// shows its "Demo data" badge; Writing Studio output is prefixed with a visible label.
function mockApi(req, res, urlPath) {
  const mocks = require("./mocks");
  if (urlPath === "/api/dictation/transcribe") return mockTranscribe(req, res);
  let raw = "";
  req.on("data", (chunk) => { raw += chunk; });
  req.on("end", () => {
    if (urlPath === "/api/dictation/cleanup") {
      let parsed = {};
      try { parsed = JSON.parse(raw || "{}"); } catch { /* answered below */ }
      return mockCleanup(req, res, parsed);
    }
    let body = {};
    try { body = JSON.parse(raw || "{}"); } catch { /* answered below */ }
    setTimeout(() => {
      if (urlPath === "/api/conversation/turn") {
        const base = body.instruction ? mocks.conversationRefined : mocks.conversationInitial;
        return json(res, 200, { ...base, mock: true });
      }
      if (urlPath === "/api/generate") {
        return json(res, 200, { ...mocks.generateResult, output: `[Preview mock] ${mocks.generateResult.output}` });
      }
      return json(res, 404, { detail: "Not available in the preview." });
    }, 900); // long enough to see the loading states
  });
}

http
  .createServer((req, res) => {
    const urlPath = decodeURIComponent(new URL(req.url, "http://localhost").pathname);
    if (urlPath.startsWith("/api/")) {
      if (MOCK && req.method === "GET" && urlPath === "/api/dictation/status") {
        return json(res, 200, { ...require("./mocks").dictationStatus, mock: true });
      }
      if (MOCK && req.method === "GET" && urlPath === "/api/conversation/status") {
        return json(res, 200, { available: true, mock: true });
      }
      if (MOCK && req.method === "POST") return mockApi(req, res, urlPath);
      return json(res, 503, { detail: "No backend in browser tests: the request was not intercepted." });
    }
    let file = path.join(ROOT, urlPath);
    if (!file.startsWith(ROOT) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
      file = path.join(ROOT, "index.html");
    }
    res.writeHead(200, { ...PAGE_HEADERS, "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
    fs.createReadStream(file).pipe(res);
  })
  .listen(PORT, "127.0.0.1", () =>
    console.log(`Serving ${ROOT} on http://127.0.0.1:${PORT}${MOCK ? " with MOCK API responses (synthetic, no AI service)" : ""}`));
