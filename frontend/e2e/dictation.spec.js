// Smart Dictation in a real browser. The microphone is Chromium's built-in fake device (a synthetic
// tone), so getUserMedia and MediaRecorder run for real and produce real compressed audio, but no
// physical microphone and no speech service are involved. Every /api call is mocked in the browser.
const fs = require("fs");
const path = require("path");
const { test, expect, respond } = require("./fixtures");
const { headerProblems, offscreenElements } = require("./layout");
const mocks = require("./mocks");

test.use({
  launchOptions: { args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] },
  permissions: ["microphone"],
});

const VIEWPORTS = [
  [320, 640], [375, 812], [390, 844], [430, 932],
  [768, 1024], [900, 900], [1024, 768],
  [1280, 720], [1366, 768], [1440, 900], [1600, 900], [1920, 1080], [2560, 1440],
];

// Optional: DICTATION_SCREENSHOT_DIR=<folder outside the repository> saves review screenshots.
async function screenshot(page, name) {
  const dir = process.env.DICTATION_SCREENSHOT_DIR;
  if (!dir) return;
  fs.mkdirSync(dir, { recursive: true });
  await page.screenshot({ path: path.join(dir, `${name}.png`) });
}

/** Enables dictation with mocked endpoints. Returns the captured uploads and cleanup requests. */
async function enableDictation(page, { transcript = mocks.TRANSCRIPTS.correction, transcribe, cleanup = mocks.cleanupResult, status = {} } = {}) {
  const calls = { uploads: [], cleanups: [] };
  // Records every stream the page opens, so tests can check that the microphone was released.
  await page.addInitScript(() => {
    window.__streams = [];
    const original = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia = async (constraints) => {
      window.__constraints = constraints;
      const stream = await original(constraints);
      window.__streams.push(stream);
      return stream;
    };
  });
  await page.route("**/api/dictation/status", (route) => route.fulfill({ json: { ...mocks.dictationStatus, ...status } }));
  await page.route("**/api/dictation/transcribe**", (route) => {
    const request = route.request();
    calls.uploads.push({
      contentType: request.headers()["content-type"],
      bytes: request.postDataBuffer()?.length ?? 0,
      language: new URL(request.url()).searchParams.get("language"),
    });
    if (transcribe) return transcribe(route);
    return respond(route, { json: { transcript, language: "auto", detected_languages: [], mock: false }, delay: 300 });
  });
  await page.route("**/api/dictation/cleanup", (route) => {
    calls.cleanups.push(route.request().postDataJSON());
    return respond(route, { json: cleanup, delay: 300 });
  });
  return calls;
}

const liveTracks = (page) => page.evaluate(() =>
  window.__streams.flatMap((s) => s.getTracks()).filter((t) => t.readyState === "live").length);

async function record(page, targetId, { seconds = 1 } = {}) {
  await page.getByTestId(`dictate-${targetId}`).click();
  const start = page.getByTestId("dictation-start");
  if (await start.isVisible().catch(() => false)) await start.click();
  await expect(page.getByTestId("dictation-recording")).toBeVisible();
  await expect(page.getByTestId("dictation-timer")).toContainText(`0:0${seconds} /`);
}

async function recordAndTranscribe(page, targetId) {
  await record(page, targetId);
  await page.getByTestId("dictation-stop").click();
  await expect(page.getByTestId("dictation-recorded")).toBeVisible();
  await page.getByTestId("dictation-transcribe").click();
  await expect(page.getByTestId("dictation-review")).toBeVisible();
}

async function startConversation(page) {
  await page.route("**/api/conversation/turn", (route) => respond(route, { json: mocks.conversationInitial }));
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-example-btn").click();
  await page.getByTestId("cs-generate-btn").click();
  await expect(page.getByTestId("cs-reply-text")).toHaveText(mocks.INITIAL_REPLY);
}

test("Writing Studio editor: record, transcribe, edit and insert at the end of existing text", async ({ page }) => {
  const calls = await enableDictation(page);
  await page.goto("/");
  await page.getByTestId("main-input").fill("Status update:");
  await page.getByTestId("dictate-main-input").click();
  await expect(page.getByTestId("dictation-privacy")).toContainText("sent to OpenAI");
  await screenshot(page, "01-privacy");
  await page.getByTestId("dictation-start").click();
  await expect(page.getByTestId("dictation-recording")).toBeVisible();
  await expect(page.getByTestId("dictation-timer")).toContainText("0:01 / 1:30");
  await screenshot(page, "02-recording");
  expect(await page.evaluate(() => window.__constraints.video)).toBe(false);

  await page.getByTestId("dictation-stop").click();
  await expect(page.getByTestId("dictation-recorded")).toBeVisible();
  expect(await liveTracks(page)).toBe(0);
  expect(calls.uploads).toEqual([]); // nothing is sent until Transcribe
  await page.getByTestId("dictation-transcribe").click();
  await expect(page.getByTestId("dictation-transcribing")).toBeVisible();
  await expect(page.getByTestId("dictation-review")).toBeVisible();
  await screenshot(page, "03-review");

  expect(calls.uploads).toHaveLength(1);
  expect(calls.uploads[0].contentType).toMatch(/^audio\/(webm|ogg|mp4)/);
  expect(calls.uploads[0].bytes).toBeGreaterThan(100);
  expect(calls.uploads[0].language).toBe("auto");

  await expect(page.getByTestId("dictation-spoken-corrections")).toContainText("actually seventy-five");
  await page.getByTestId("dictation-transcript").fill("We completed 75 interviews today and cannot commit to Friday.");
  await page.getByTestId("dictation-insert").click();
  await expect(page.getByTestId("dictation-dialog")).toBeHidden();
  await expect(page.getByTestId("main-input")).toHaveValue("Status update: We completed 75 interviews today and cannot commit to Friday.");
  await expect(page.getByTestId("main-input")).toBeFocused();
  await expect(page.getByTestId("context-panel")).toHaveAttribute("aria-label", "Quick start"); // nothing generated
});

test("Writing Studio additional context: a multi-line transcript becomes one line", async ({ page }) => {
  await enableDictation(page, { transcript: "Formal tone.\nMention Monday." });
  await page.goto("/");
  await recordAndTranscribe(page, "context-input");
  await expect(page.getByTestId("dictation-single-line")).toBeVisible();
  await page.getByTestId("dictation-insert").click();
  await expect(page.getByTestId("context-input")).toHaveValue("Formal tone. Mention Monday.");
});

test("Conversation intention: a correction is acknowledged, a conflict resolved, and nothing is generated", async ({ page }) => {
  // "We will finish by Friday, no sorry, we cannot promise Friday. Please request Monday instead."
  await enableDictation(page, { transcript: mocks.TRANSCRIPTS.ambiguous });
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  await recordAndTranscribe(page, "cs-intent");
  await expect(page.getByTestId("dictation-spoken-corrections")).toContainText("no sorry");
  await expect(page.getByTestId("dictation-conflict")).toContainText("Friday");
  await expect(page.getByTestId("dictation-insert")).toBeDisabled();
  await page.getByTestId("dictation-confirm-corrections").check();
  await expect(page.getByTestId("dictation-insert")).toBeDisabled(); // acknowledging does not resolve the conflict
  const meant = "We cannot promise Friday. Please request Monday instead.";
  await page.getByTestId("dictation-transcript").fill(meant);
  await page.getByTestId("dictation-insert").click();
  await expect(page.getByTestId("cs-intent-input")).toHaveValue(meant);
  await expect(page.getByTestId("cs-compose")).toBeVisible(); // no request was made
});

test("Stage A live finding: a lost 'No, wait' still triggers a conflict warning and confirmation", async ({ page }) => {
  // Text returned by gpt-transcribe in the Stage A live test (16 Dec 2026), replayed here as a mock.
  await enableDictation(page, { transcript: mocks.TRANSCRIPTS.stageA2 });
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-received-input").fill("Can you confirm Friday?");
  await recordAndTranscribe(page, "cs-intent");
  await expect(page.getByTestId("dictation-spoken-corrections")).toHaveCount(0);
  await expect(page.getByTestId("dictation-conflict")).toContainText(
    'Friday: "We will finish this by Friday." but "We cannot commit to the Friday."');
  await expect(page.getByTestId("dictation-insert")).toBeDisabled();
  await expect(page.getByTestId("dictation-insert-reason")).toContainText("resolve the conflicting commitment");
  await expect(page.getByTestId("dictation-confirm-corrections")).toHaveCount(0); // no generic checkbox
  await screenshot(page, "11-stage-a-conflict");
  // Resolving by editing: keep only the refusal.
  const resolved = mocks.TRANSCRIPTS.stageA2.replace("We will finish this by Friday. I know it. ", "");
  await page.getByTestId("dictation-transcript").fill(resolved);
  await expect(page.getByTestId("dictation-conflicts")).toHaveCount(0);
  await page.getByTestId("dictation-insert").click();
  await expect(page.getByTestId("cs-intent-input")).toHaveValue(resolved);
  await expect(page.getByTestId("cs-received-input")).toHaveValue("Can you confirm Friday?");
  await expect(page.getByTestId("cs-compose")).toBeVisible(); // nothing generated
});

test("replay of the recorded live cleanup: compare, choose, resolve and insert without generating", async ({ page }) => {
  const live = mocks.stageALive.cleanup.response;
  const calls = await enableDictation(page, { transcript: mocks.TRANSCRIPTS.stageA2, cleanup: live });
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  await recordAndTranscribe(page, "cs-intent");
  await page.getByTestId("dictation-cleanup").click();
  await expect(page.getByTestId("dictation-compare")).toBeVisible();
  expect(calls.cleanups).toEqual([{ transcript: mocks.TRANSCRIPTS.stageA2 }]);
  await expect(page.getByTestId("dictation-review-notes")).toContainText("Both are kept as spoken");
  await expect(page.getByTestId("dictation-corrections")).toContainText(live.possible_corrections[0].proposed);
  await expect(page.getByLabel("Original transcript")).toBeChecked();
  await page.getByLabel(/Cleaned version/).check();
  await expect(page.getByTestId("dictation-transcript")).toHaveValue(live.cleaned_transcript);
  await expect(page.getByTestId("dictation-conflict")).toContainText("Friday"); // still unresolved after cleanup
  await expect(page.getByTestId("dictation-insert")).toBeDisabled();
  await screenshot(page, "12-stage-a-cleanup-replay");
  await expect(page.getByTestId("dictation-conflicts").getByRole("checkbox")).toHaveCount(0); // no override
  // Select the commitment the speaker withdrew, delete it, and insert what is left.
  await page.getByTestId("dictation-select-commitment").click();
  await page.keyboard.press("Delete");
  await expect(page.getByTestId("dictation-conflicts")).toHaveCount(0);
  const resolved = live.cleaned_transcript.replace("We will finish this by Friday.", "");
  await expect(page.getByTestId("dictation-transcript")).toHaveValue(resolved);
  await page.getByTestId("dictation-insert").click();
  await expect(page.getByTestId("cs-intent-input")).toHaveValue(resolved.trim());
  await expect(page.getByTestId("cs-compose")).toBeVisible();
});

test("Conversation refinement: dictation fills the box, never applies it, and respects the limit", async ({ page }) => {
  await enableDictation(page, { transcript: mocks.TRANSCRIPTS.long });
  await page.goto("/");
  let turns = 0;
  await page.route("**/api/conversation/turn", (route) => {
    turns += 1;
    return respond(route, { json: mocks.conversationInitial });
  });
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-example-btn").click();
  await page.getByTestId("cs-generate-btn").click();
  await expect(page.getByTestId("cs-reply-text")).toHaveText(mocks.INITIAL_REPLY);

  await recordAndTranscribe(page, "cs-instruction");
  const over = mocks.TRANSCRIPTS.long.length - 1000;
  await expect(page.getByTestId("dictation-capacity")).toContainText(`${over} over the 1,000-character limit`);
  await expect(page.getByTestId("dictation-insert")).toBeDisabled();
  await screenshot(page, "04-over-limit");
  await page.getByTestId("dictation-transcript").fill(mocks.TRANSCRIPTS.refinement);
  await expect(page.getByTestId("dictation-insert")).toBeEnabled();
  await page.getByTestId("dictation-insert").click();
  await expect(page.getByTestId("cs-instruction-input")).toHaveValue(mocks.TRANSCRIPTS.refinement);
  await page.waitForTimeout(300);
  expect(turns).toBe(1); // the refinement was not applied
  await expect(page.getByTestId("cs-reply-text")).toHaveText(mocks.INITIAL_REPLY);
});

test("cancelling a recording releases the microphone and uploads nothing", async ({ page }) => {
  const calls = await enableDictation(page);
  await page.goto("/");
  await page.getByTestId("main-input").fill("Keep me");
  await record(page, "main-input");
  expect(await liveTracks(page)).toBe(1);
  await page.getByTestId("dictation-cancel").click();
  await expect(page.getByTestId("dictation-dialog")).toBeHidden();
  expect(await liveTracks(page)).toBe(0);
  expect(calls.uploads).toEqual([]);
  await expect(page.getByTestId("main-input")).toHaveValue("Keep me");
  await expect(page.getByTestId("dictate-main-input")).toBeFocused();
});

test("a denied microphone permission is explained and nothing changes", async ({ page }) => {
  await enableDictation(page);
  // Explicit mock: the fake media device always grants, so denial is simulated in the page.
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException("Permission denied", "NotAllowedError"));
  });
  await page.goto("/");
  await page.getByTestId("main-input").fill("Unchanged");
  await page.getByTestId("dictate-main-input").click();
  await page.getByTestId("dictation-start").click();
  await expect(page.getByTestId("dictation-error")).toContainText("blocked or dismissed");
  await screenshot(page, "05-permission-denied");
  await page.getByTestId("dictation-cancel").click();
  await expect(page.getByTestId("main-input")).toHaveValue("Unchanged");
});

test("cleanup: decide each correction, change a decision, edit by hand, and insert", async ({ page }) => {
  const calls = await enableDictation(page, {
    transcript: mocks.TRANSCRIPTS.multiple, cleanup: mocks.cleanupAnswer(mocks.TRANSCRIPTS.multiple, mocks.CLEANUPS.multiple),
  });
  await page.goto("/");
  await recordAndTranscribe(page, "main-input");
  expect(calls.cleanups).toEqual([]); // never automatic
  await page.getByTestId("dictation-cleanup").click();
  const text = page.getByTestId("dictation-transcript");
  const items = page.getByTestId("dictation-suggestion");
  await expect(items).toHaveCount(3);
  await expect(text).toHaveValue(mocks.TRANSCRIPTS.multiple); // the original stays selected and unchanged
  await page.getByLabel(/Cleaned version/).check();
  await expect(text).toHaveValue(mocks.CLEANUPS.multiple.cleaned);
  await expect(page.getByTestId("dictation-undecided")).toContainText("3 suggestions are undecided");
  await screenshot(page, "06-cleanup-suggestions");

  // The last one first: the others must still land in the right place afterwards.
  await items.nth(2).getByTestId("dictation-accept").click();
  await expect(text).toHaveValue("We ordered ninety, sorry, ninety-five chairs from Lotus Textile. The delivery is like on 14 March.");
  await items.nth(0).getByTestId("dictation-accept").click();
  await items.nth(1).getByTestId("dictation-reject").click();
  await expect(text).toHaveValue("We ordered ninety-five chairs from Lotus Textile. The delivery is like on 14 March.");
  await expect(items.nth(1)).toHaveAttribute("data-status", "rejected");
  // Changing a decision restores the spoken words exactly.
  await items.nth(0).getByTestId("dictation-reject").click();
  await expect(text).toHaveValue("We ordered ninety, sorry, ninety-five chairs from Lotus Textile. The delivery is like on 14 March.");
  await items.nth(0).getByTestId("dictation-accept").click();

  // A manual edit elsewhere keeps the decisions; an edit inside one switches it off.
  await text.press("Control+Home"); // "Home" alone stops at the start of the wrapped line
  await page.keyboard.type("Hello. ");
  await items.nth(0).getByTestId("dictation-reject").click();
  await expect(text).toHaveValue("Hello. We ordered ninety, sorry, ninety-five chairs from Lotus Textile. The delivery is like on 14 March.");
  await text.fill("Hello. We ordered ninety chairs from Lotus Textile. The delivery is like on 14 March.");
  await expect(items.nth(0)).toHaveAttribute("data-status", "stale");
  await expect(items.nth(0).getByTestId("dictation-accept")).toHaveCount(0);
  await expect(items.nth(2)).toHaveAttribute("data-status", "accepted");

  // The original version has kept its own text throughout, and no decision made a request.
  await page.getByLabel("Original transcript").check();
  await expect(text).toHaveValue(mocks.TRANSCRIPTS.multiple);
  await page.getByLabel(/Cleaned version/).check();
  await page.getByTestId("dictation-insert").click();
  await expect(page.getByTestId("main-input")).toHaveValue("Hello. We ordered ninety chairs from Lotus Textile. The delivery is like on 14 March.");
  expect(calls.cleanups).toEqual([{ transcript: mocks.TRANSCRIPTS.multiple }]);
  expect(calls.uploads).toHaveLength(1);
});

test("a suggestion that would remove other words says so before it is accepted", async ({ page }) => {
  await enableDictation(page, { transcript: mocks.TRANSCRIPTS.loss, cleanup: mocks.cleanupAnswer(mocks.TRANSCRIPTS.loss, mocks.CLEANUPS.loss) });
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto("/");
  await recordAndTranscribe(page, "main-input");
  await page.getByTestId("dictation-cleanup").click();
  await page.getByLabel(/Cleaned version/).check();
  const loss = page.getByTestId("dictation-also-removes");
  await expect(loss).toContainText('Also removes: "estimated", "hall", "budget"');
  await expect(page.getByTestId("dictation-transcript")).toHaveValue(mocks.CLEANUPS.loss.cleaned); // nothing applied yet
  const inside = await loss.evaluate((el) => el.getBoundingClientRect().right <= el.closest("[data-testid='dictation-dialog']").getBoundingClientRect().right);
  expect(inside).toBe(true);
  await loss.scrollIntoViewIfNeeded();
  await screenshot(page, "06c-also-removes-320");
  await page.getByTestId("dictation-accept").click();
  await expect(page.getByTestId("dictation-transcript")).toHaveValue("The revised estimate is 1,75,000 rupees excluding tax.");
  await page.getByTestId("dictation-reject").click();
  await expect(page.getByTestId("dictation-transcript")).toHaveValue(mocks.CLEANUPS.loss.cleaned);
});

test("a cleaned version that changed a number or a refusal cannot be chosen", async ({ page }) => {
  await enableDictation(page, { cleanup: mocks.cleanupRisky });
  await page.goto("/");
  await recordAndTranscribe(page, "main-input");
  await page.getByTestId("dictation-cleanup").click();
  await expect(page.getByTestId("dictation-risk")).toContainText("cannot be used");
  await expect(page.getByTestId("dictation-risk")).toContainText("numbers, negations");
  await expect(page.getByLabel(/Cleaned version/)).toBeDisabled();
  await page.getByTestId("dictation-insert").click();
  await expect(page.getByTestId("main-input")).toHaveValue(mocks.TRANSCRIPTS.correction);
});

test("Conversation Studio: accepting a retraction clears the conflict, undoing it blocks again, nothing is generated", async ({ page }) => {
  const turns = [];
  await enableDictation(page, {
    transcript: mocks.TRANSCRIPTS.ambiguous, cleanup: mocks.cleanupAnswer(mocks.TRANSCRIPTS.ambiguous, mocks.CLEANUPS.ambiguous),
  });
  await page.route("**/api/conversation/turn", (route) => { turns.push(1); return respond(route, { json: mocks.conversationInitial }); });
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  await recordAndTranscribe(page, "cs-intent");
  await page.getByTestId("dictation-confirm-corrections").check();
  await page.getByTestId("dictation-cleanup").click();
  await page.getByLabel(/Cleaned version/).check();
  await expect(page.getByTestId("dictation-insert")).toBeDisabled();
  // Stage 2: taking back a promise changes a "not", so accepting asks once more before anything is applied.
  await page.getByTestId("dictation-accept").click();
  await expect(page.getByTestId("dictation-confirm-impact")).toContainText("a \"not\" or \"no\"");
  await expect(page.getByTestId("dictation-conflict")).toContainText("Friday"); // still both statements: nothing changed yet
  await expect(page.getByTestId("dictation-insert")).toBeDisabled();
  await page.getByTestId("dictation-confirm-accept").click();
  await expect(page.getByTestId("dictation-conflicts")).toHaveCount(0);
  await expect(page.getByTestId("dictation-insert")).toBeEnabled();
  await page.getByTestId("dictation-reject").click();
  await expect(page.getByTestId("dictation-conflict")).toContainText("Friday");
  await expect(page.getByTestId("dictation-confirm-corrections")).not.toBeChecked(); // the earlier check does not carry over
  await expect(page.getByTestId("dictation-insert")).toBeDisabled();
  await page.getByTestId("dictation-accept").click();
  await page.getByTestId("dictation-confirm-accept").click();
  await page.getByTestId("dictation-insert").click();
  await expect(page.getByTestId("cs-intent-input")).toHaveValue("We cannot promise Friday. Please request Monday instead.");
  await expect(page.getByTestId("cs-compose")).toBeVisible();
  expect(turns).toEqual([]);
});

for (const [width, theme] of [[320, "dark"], [375, "light"], [1280, "dark"]]) {
  test(`a high-impact correction asks for a second confirmation, by keyboard, at ${width}px (${theme})`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.addInitScript((value) => localStorage.setItem("writewise.theme", value), theme);
    await enableDictation(page, {
      transcript: mocks.TRANSCRIPTS.condition, cleanup: mocks.cleanupAnswer(mocks.TRANSCRIPTS.condition, mocks.CLEANUPS.condition),
    });
    await page.goto("/");
    await recordAndTranscribe(page, "main-input");
    await page.getByTestId("dictation-cleanup").click();
    const text = page.getByTestId("dictation-transcript");
    const spoken = mocks.TRANSCRIPTS.condition;
    await expect(page.getByTestId("dictation-high-impact")).toContainText("a condition or limit");

    // Enter on "Accept" opens the second step with the focus on the safe choice. Nothing is applied.
    await page.getByTestId("dictation-accept").focus();
    await page.keyboard.press("Enter");
    const step = page.getByTestId("dictation-confirm-impact");
    await expect(step).toBeVisible();
    await expect(page.getByTestId("dictation-confirm-cancel")).toBeFocused();
    await expect(page.getByTestId("dictation-confirm-original")).toHaveText("the blue bill only if signed, sorry, the red bill");
    await expect(page.getByTestId("dictation-confirm-proposed")).toHaveText("the red bill");
    await expect(text).toHaveValue(spoken);
    // It fits the dialog, and its two buttons are large enough to tap.
    const fits = await step.evaluate((el) => {
      const dialog = el.closest("[data-testid='dictation-dialog']").getBoundingClientRect();
      const box = el.getBoundingClientRect();
      return box.left >= dialog.left && box.right <= dialog.right + 1 && [...el.querySelectorAll("button")].every((b) => b.getBoundingClientRect().height >= 44);
    });
    expect(fits).toBe(true);
    await step.scrollIntoViewIfNeeded();
    await screenshot(page, `06e-high-impact-confirm-${width}-${theme}`);

    // Escape leaves the step, not the dialog, and gives the focus back to "Accept".
    await page.keyboard.press("Escape");
    await expect(step).toHaveCount(0);
    await expect(page.getByTestId("dictation-review")).toBeVisible();
    await expect(page.getByTestId("dictation-accept")).toBeFocused();
    await expect(text).toHaveValue(spoken);

    // Enter, Tab to "Yes, change it", Enter: applied. Pressing "Accept" again takes it back without a question.
    await page.keyboard.press("Enter");
    await expect(page.getByTestId("dictation-confirm-cancel")).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByTestId("dictation-confirm-accept")).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(text).toHaveValue("Pay the red bill.");
    await expect(page.getByTestId("dictation-suggestion")).toHaveAttribute("data-status", "accepted");
    await expect(page.getByTestId("dictation-accept")).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(text).toHaveValue(spoken);
    await expect(step).toHaveCount(0);

    // The field gets what the transcript says: the user's own words, since the correction was taken back.
    await page.getByTestId("dictation-insert").click();
    await expect(page.getByTestId("main-input")).toHaveValue(spoken);
  });
}

for (const [width, theme] of [[320, "light"], [375, "dark"], [1280, "light"]]) {
  test(`suggested corrections fit and can be used by keyboard at ${width}px (${theme})`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.addInitScript((value) => localStorage.setItem("writewise.theme", value), theme);
    await enableDictation(page, {
      transcript: mocks.TRANSCRIPTS.multiple, cleanup: mocks.cleanupAnswer(mocks.TRANSCRIPTS.multiple, mocks.CLEANUPS.multiple),
    });
    await page.goto("/");
    await recordAndTranscribe(page, "main-input");
    await page.getByTestId("dictation-cleanup").click();
    await page.getByLabel(/Cleaned version/).check();
    const problems = await page.getByTestId("dictation-dialog").evaluate((dialog) => {
      const box = dialog.getBoundingClientRect();
      return [...dialog.querySelectorAll("[data-testid='dictation-suggestions'] *")]
        .filter((el) => { const r = el.getBoundingClientRect(); return r.width > 1 && (r.right > box.right + 1 || r.left < box.left - 1); })
        .map((el) => el.className);
    });
    expect(problems).toEqual([]);
    const accept = page.getByTestId("dictation-accept").first();
    expect((await accept.boundingBox()).height).toBeGreaterThanOrEqual(44);
    await accept.focus();
    await page.keyboard.press("Enter");
    await expect(accept).toHaveAttribute("aria-pressed", "true");
    await expect(accept).toBeFocused();
    await page.keyboard.press("Tab");
    await page.keyboard.press("Space"); // Reject
    await expect(page.getByTestId("dictation-suggestion").first()).toHaveAttribute("data-status", "rejected");
    await page.getByTestId("dictation-suggestions").scrollIntoViewIfNeeded();
    await screenshot(page, `06b-suggestions-${width}-${theme}`);
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("dictation-dialog")).toBeHidden();
    await expect(page.getByTestId("main-input")).toHaveValue("");
  });
}

test("switching studio while recording stops the microphone and keeps the recording", async ({ page }) => {
  const calls = await enableDictation(page);
  await page.goto("/");
  await record(page, "main-input");
  // The modal covers the switch, so this simulates a switch that happens anyway.
  await page.evaluate(() => document.querySelector("[data-testid='studio-conversation']").click());
  await expect(page.getByTestId("dictation-stop-reason")).toContainText("switched studio");
  expect(await liveTracks(page)).toBe(0);
  expect(calls.uploads).toEqual([]);
});

test("a late transcription after cancelling is ignored", async ({ page }) => {
  await enableDictation(page, {
    transcribe: (route) => respond(route, { json: { transcript: "Late text", mock: false }, delay: 1500 }),
  });
  await page.goto("/");
  await page.getByTestId("main-input").fill("Before");
  await record(page, "main-input");
  await page.getByTestId("dictation-stop").click();
  await page.getByTestId("dictation-transcribe").click();
  await expect(page.getByTestId("dictation-transcribing")).toBeVisible();
  await screenshot(page, "07-transcribing");
  await page.getByTestId("dictation-cancel").click();
  await page.waitForTimeout(2000);
  await expect(page.getByTestId("dictation-dialog")).toBeHidden();
  await expect(page.getByTestId("main-input")).toHaveValue("Before");
});

test("a transcription error is shown and the recording can be retried", async ({ page }) => {
  let attempts = 0;
  await enableDictation(page, {
    transcribe: (route) => {
      attempts += 1;
      return attempts === 1
        ? respond(route, { status: 504, json: { detail: "Transcription took too long. Please try again." } })
        : respond(route, { json: { transcript: "Second attempt.", mock: false } });
    },
  });
  await page.goto("/");
  await record(page, "main-input");
  await page.getByTestId("dictation-stop").click();
  await page.getByTestId("dictation-transcribe").click();
  await expect(page.getByTestId("dictation-error")).toContainText("took too long");
  await screenshot(page, "08-error");
  await page.getByTestId("dictation-retry").click();
  await expect(page.getByTestId("dictation-transcript")).toHaveValue("Second attempt.");
});

test("a spent transcription cap disables the microphones with a reason and keeps typed text", async ({ page }) => {
  const calls = await enableDictation(page, {
    transcribe: (route) => respond(route, { status: 429, json: {
      detail: "The live transcription limit for this server session has been reached, so nothing was sent. Your text has not changed.",
      limit_reached: "transcription",
    } }),
  });
  await page.goto("/");
  await page.getByTestId("main-input").fill("Typed before");
  await record(page, "main-input");
  await page.getByTestId("dictation-stop").click();
  await page.getByTestId("dictation-transcribe").click();
  await expect(page.getByTestId("dictation-error")).toContainText("limit for this server session");
  await expect(page.getByTestId("dictation-retry")).toHaveCount(0);
  await expect(page.getByTestId("dictation-record-again")).toHaveCount(0);
  await screenshot(page, "08b-transcription-cap");
  await page.getByTestId("dictation-cancel").click();
  await expect(page.getByTestId("dictation-dialog")).toBeHidden();
  await expect(page.getByTestId("main-input")).toHaveValue("Typed before");
  for (const id of ["main-input", "context-input"]) {
    await expect(page.getByTestId(`dictate-${id}`)).toBeDisabled();
    await expect(page.getByTestId(`dictate-${id}`)).toHaveAttribute("title", "Dictation limit reached for this server session");
  }
  expect(calls.uploads).toHaveLength(1);
});

test("a spent cleanup cap removes only cleanup; editing, insertion and new dictation still work", async ({ page }) => {
  const calls = await enableDictation(page);
  // Registered later, so it takes precedence over the default cleanup mock.
  await page.route("**/api/dictation/cleanup", (route) => {
    calls.cleanups.push(route.request().postDataJSON());
    return respond(route, { status: 429, json: {
      detail: "The live cleanup limit for this server session has been reached, so nothing was sent. Your text has not changed.",
      limit_reached: "cleanup",
    } });
  });
  await page.goto("/");
  await recordAndTranscribe(page, "main-input");
  await page.getByTestId("dictation-cleanup").click();
  await expect(page.getByTestId("dictation-cleanup-error")).toContainText("cleanup limit for this server session");
  await expect(page.getByTestId("dictation-cleanup")).toHaveCount(0);
  await expect(page.getByTestId("dictation-cleanup-unavailable")).toContainText("You can still edit and use the transcript");
  await screenshot(page, "08c-cleanup-cap");
  await page.getByTestId("dictation-transcript").fill("Edited after the cap.");
  await page.getByTestId("dictation-insert").click();
  await expect(page.getByTestId("main-input")).toHaveValue("Edited after the cap.");
  await expect(page.getByTestId("dictate-context-input")).toBeEnabled();
  await recordAndTranscribe(page, "context-input");
  await expect(page.getByTestId("dictation-cleanup")).toHaveCount(0);
  await expect(page.getByTestId("dictation-cleanup-unavailable")).toBeVisible();
  expect(calls.cleanups).toHaveLength(1);
});

test("a provider rate limit is temporary: the same recording can be sent again", async ({ page }) => {
  let attempts = 0;
  await enableDictation(page, {
    transcribe: (route) => {
      attempts += 1;
      return attempts === 1
        ? respond(route, { status: 429, json: { detail: "Transcription is busy right now. Please try again in a moment." } })
        : respond(route, { json: { transcript: "After the rate limit.", mock: false } });
    },
  });
  await page.goto("/");
  await record(page, "main-input");
  await page.getByTestId("dictation-stop").click();
  await page.getByTestId("dictation-transcribe").click();
  await expect(page.getByTestId("dictation-error")).toContainText("busy right now");
  await page.getByTestId("dictation-retry").click();
  await expect(page.getByTestId("dictation-transcript")).toHaveValue("After the rate limit.");
  await page.getByTestId("dictation-cancel").click();
  await expect(page.getByTestId("dictate-context-input")).toBeEnabled();
});

test("keyboard: open, record, stop, transcribe and cancel without a mouse; focus returns", async ({ page }) => {
  await enableDictation(page);
  await page.goto("/");
  await page.getByTestId("dictate-main-input").focus();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("dictation-start")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("dictation-stop")).toBeFocused();
  await expect(page.getByTestId("dictation-timer")).toContainText("0:01");
  await page.keyboard.press("Space");
  await expect(page.getByTestId("dictation-transcribe")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("dictation-transcript")).toBeFocused();
  const outline = await page.getByTestId("dictation-transcript").evaluate((el) => getComputedStyle(el).outlineStyle);
  expect(outline).not.toBe("none");
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("dictation-dialog")).toBeHidden();
  await expect(page.getByTestId("dictate-main-input")).toBeFocused();
  await expect(page.getByTestId("main-input")).toHaveValue("");
});

for (const theme of ["light", "dark"]) {
  test(`the dialog uses the ${theme} theme colours`, async ({ page }) => {
    await enableDictation(page);
    await page.goto("/");
    await page.getByTestId(`theme-${theme}`).click();
    await recordAndTranscribe(page, "main-input");
    const colours = await page.getByTestId("dictation-dialog").evaluate((el) => {
      const root = getComputedStyle(document.documentElement);
      const probe = document.createElement("div");
      probe.style.background = root.getPropertyValue("--surface");
      document.body.appendChild(probe);
      const expected = getComputedStyle(probe).backgroundColor;
      probe.remove();
      return { actual: getComputedStyle(el).backgroundColor, expected, text: getComputedStyle(el).color };
    });
    expect(colours.actual).toBe(colours.expected);
    expect(colours.text).not.toBe(colours.actual);
    await screenshot(page, `09-review-${theme}`);
  });
}

test("System theme: the dialog follows the operating system", async ({ page }) => {
  await enableDictation(page);
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  await page.getByTestId("theme-system").click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByTestId("dictate-main-input").click();
  const dark = await page.getByTestId("dictation-dialog").evaluate((el) => getComputedStyle(el).backgroundColor);
  await page.emulateMedia({ colorScheme: "light" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  const light = await page.getByTestId("dictation-dialog").evaluate((el) => getComputedStyle(el).backgroundColor);
  expect(dark).not.toBe(light);
});

test("phone: microphone targets are large enough and the review fits the screen", async ({ page }) => {
  await enableDictation(page, { transcript: mocks.TRANSCRIPTS.correction });
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  for (const [studio, ids] of [["writing", ["main-input", "context-input"]], ["conversation", ["cs-intent"]]]) {
    await page.getByTestId(`studio-${studio}`).click();
    for (const id of ids) {
      const button = page.getByTestId(`dictate-${id}`);
      await button.scrollIntoViewIfNeeded();
      // The visible button is 28px; its touch area extends 8px past the border on every side (44px).
      const hits = await button.evaluate((el) => {
        const r = el.getBoundingClientRect();
        const points = [[r.left - 7, r.top + r.height / 2], [r.right + 7, r.top + r.height / 2],
          [r.left + r.width / 2, r.top - 7], [r.left + r.width / 2, r.bottom + 7]];
        return points.map(([x, y]) => {
          const hit = document.elementFromPoint(x, y);
          return el.contains(hit) || `${Math.round(x)},${Math.round(y)} -> ${hit?.tagName}.${hit?.className}`;
        });
      });
      expect(hits, `${id} touch area`).toEqual([true, true, true, true]);
    }
  }
  await page.getByTestId("studio-writing").click();
  await recordAndTranscribe(page, "main-input");
  await screenshot(page, "10-phone-review");
  const fit = await page.getByTestId("dictation-dialog").evaluate((el) => {
    const r = el.getBoundingClientRect();
    const buttons = [...el.querySelectorAll(".dictation-actions button")].map((b) => b.getBoundingClientRect().height);
    return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: innerWidth, height: innerHeight, scrollX: el.scrollWidth - el.clientWidth, buttons };
  });
  expect(fit.left).toBeGreaterThanOrEqual(0);
  expect(fit.right).toBeLessThanOrEqual(fit.width);
  expect(fit.top).toBeGreaterThanOrEqual(0);
  expect(fit.bottom).toBeLessThanOrEqual(fit.height);
  expect(fit.scrollX).toBe(0);
  fit.buttons.forEach((height) => expect(height).toBeGreaterThanOrEqual(44));
});

for (const [width, height] of VIEWPORTS) {
  test(`dictation controls fit at ${width}x${height} without moving the editors`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    // Field positions without dictation, then with it: the controls must not move the editors.
    const settled = async () => {
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(200);
      return Promise.all(["main-input", "context-input"].map((id) => page.getByTestId(id).boundingBox()));
    };
    await page.goto("/");
    const before = await settled();
    await page.unroute("**/api/dictation/status");
    await enableDictation(page);
    await page.goto("/");
    await expect(page.getByTestId("dictate-main-input")).toBeVisible();
    const after = await settled();
    // The main editor does not move at any size.
    expect(Math.abs(after[0].y - before[0].y), "editor top").toBeLessThanOrEqual(1);
    expect(Math.abs(after[0].height - before[0].height), "editor height").toBeLessThanOrEqual(1);
    // Known and documented: between about 385 and 425px, "Additional context (optional)" needs a second
    // line once the microphone sits beside it. The field may move down by that one line, no more.
    const lineHeight = await page.locator(".option-field .input-label").evaluate((el) => parseFloat(getComputedStyle(el).lineHeight) || 18);
    expect(after[1].y - before[1].y, "context field top").toBeGreaterThanOrEqual(-1);
    expect(after[1].y - before[1].y, "context field top").toBeLessThanOrEqual(lineHeight + 1);
    expect(Math.abs(after[1].height - before[1].height), "context field height").toBeLessThanOrEqual(1);
    const clipped = await page.locator(".field-label-row").evaluateAll((rows) =>
      rows.filter((row) => row.offsetParent && row.scrollWidth > row.clientWidth + 1).length);
    expect(clipped, "clipped label rows").toBe(0);

    for (const studio of ["writing", "conversation"]) {
      await page.getByTestId(`studio-${studio}`).click();
      await expect.poll(() => headerProblems(page), { message: `${studio} header` }).toEqual([]);
      expect(await offscreenElements(page), `${studio} page`).toEqual([]);
    }
    await page.getByTestId("studio-writing").click();
    for (const [id, count] of [["main-input", "main-input-count"], ["context-input", "context-input-count"]]) {
      await expect(page.getByTestId(`dictate-${id}`)).toBeVisible();
      await expect(page.getByTestId(count)).toBeVisible();
    }
    await expect(page.getByTestId("clear-input-btn")).toBeVisible();
    await page.getByTestId("studio-conversation").click();
    await expect(page.getByTestId("dictate-cs-intent")).toBeVisible();
    await expect(page.getByTestId("cs-intent-count")).toBeVisible();
    // Side by side (900px and wider), the two Conversation Studio editor cards stay aligned, as
    // layout.spec.js defines it. Narrower screens stack them by design.
    if (width >= 900) {
      const cards = await page.evaluate(() => [...document.querySelectorAll(".cs-field")].slice(0, 2).map((el) => {
        const r = el.getBoundingClientRect();
        return { top: r.top, height: r.height };
      }));
      expect(Math.abs(cards[0].top - cards[1].top)).toBeLessThanOrEqual(1);
      expect(Math.abs(cards[0].height - cards[1].height)).toBeLessThanOrEqual(1);
    }
  });
}

test("refinement row keeps Apply usable with the microphone beside it, on desktop and phone", async ({ page }) => {
  await enableDictation(page);
  await page.goto("/");
  await startConversation(page);
  for (const width of [1366, 375]) {
    await page.setViewportSize({ width, height: 800 });
    await expect(page.getByTestId("dictate-cs-instruction")).toBeVisible();
    await expect(page.getByTestId("cs-refine-btn")).toBeVisible();
    expect(await offscreenElements(page)).toEqual([]);
    const sizes = await page.evaluate(() => ["dictate-cs-instruction", "cs-refine-btn"].map((id) => {
      const r = document.querySelector(`[data-testid='${id}']`).getBoundingClientRect();
      return { width: r.width, height: r.height };
    }));
    sizes.forEach((size) => expect(size.height).toBeGreaterThanOrEqual(44));
    expect(sizes[0].width).toBeGreaterThanOrEqual(44);
  }
});
