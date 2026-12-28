// Smart Dictation through the real App. axios is mocked and the microphone is a fake, so nothing
// leaves the test and no real microphone is used.
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import axios from "axios";
import App from "@/App";
import { installFakeMedia, uninstallFakeMedia } from "@/testing/fakeMedia";
// Recorded Stage A live results (16 Dec 2026), shared with the browser tests and the preview.
import stageALive from "../../../e2e/stage-a-live.json";

jest.mock("axios");

const STATUS = { available: true, cleanup_available: true, mock: false, max_seconds: 90, max_audio_bytes: 3_000_000 };
const RAW = "Um we completed seventy interviews actually seventy-five today and we can't promise Friday.";
const TURN = {
  turn_type: "initial",
  understanding: { summary: "s", sender_concerns: [], requested_actions: [], deadlines: [], uncertainties: [] },
  reply: "Draft reply.",
  commentary: null,
  clarifying_question: null,
  facts: [],
  constraints: [],
  ledger_changes: [],
  warnings: [],
  suggestions: [],
  secrets_redacted: null,
  mock: false,
};

let media;
let posts;
let transcribeResult;

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

beforeEach(() => {
  media = installFakeMedia();
  posts = [];
  transcribeResult = () => Promise.resolve({ data: { transcript: RAW, mock: false, language: "auto" } });
  axios.get.mockReset();
  axios.get.mockImplementation((url) => {
    if (url.endsWith("/api/dictation/status")) return Promise.resolve({ data: STATUS });
    // Phase 7: the application also asks whether Conversation Studio is available.
    if (url.endsWith("/api/conversation/status")) return Promise.resolve({ data: { available: true, mock: false } });
    return Promise.reject(new Error("Unexpected GET"));
  });
  axios.post.mockReset();
  axios.post.mockImplementation((url, body, config) => {
    posts.push({ url, body, config });
    if (url.endsWith("/api/dictation/transcribe")) return transcribeResult(config);
    if (url.endsWith("/api/conversation/turn")) return Promise.resolve({ data: TURN });
    return Promise.reject(new Error(`Unexpected POST ${url}`));
  });
});

afterEach(() => {
  uninstallFakeMedia();
  jest.useRealTimers();
});

const workspace = () => screen.getByRole("group", { name: "Workspace" });
const studioButton = (name) => within(workspace()).getByRole("button", { name });
const dialog = () => screen.getByTestId("dictation-dialog");
const postsTo = (path) => posts.filter((p) => p.url.endsWith(path));

async function renderApp() {
  const view = render(<App />);
  await screen.findByTestId("dictate-main-input");
  return view;
}

/** Opens the dialog for a field and starts recording (accepting the privacy notice on first use). */
async function startRecording(targetId) {
  fireEvent.click(screen.getByTestId(`dictate-${targetId}`));
  const start = screen.queryByTestId("dictation-start");
  if (start) fireEvent.click(start);
  await screen.findByTestId("dictation-recording");
}

async function recordAndTranscribe(targetId) {
  await startRecording(targetId);
  fireEvent.click(screen.getByTestId("dictation-stop"));
  await screen.findByTestId("dictation-recorded");
  fireEvent.click(screen.getByTestId("dictation-transcribe"));
  await screen.findByTestId("dictation-review");
}

function setTranscript(text) {
  fireEvent.change(screen.getByTestId("dictation-transcript"), { target: { value: text } });
}

// ---------- Availability and accessibility ----------

test("no microphone controls are shown when the server does not offer dictation", async () => {
  axios.get.mockImplementation(() => Promise.resolve({ data: { available: false } }));
  render(<App />);
  await act(async () => {});
  expect(screen.queryByTestId("dictate-main-input")).toBeNull();
  expect(screen.queryByTestId("dictate-cs-intent")).toBeNull();
});

test("each primary field has a labelled microphone button and the received message has none", async () => {
  await renderApp();
  expect(screen.getByRole("button", { name: "Dictate into Your text" })).toHaveAttribute("aria-haspopup", "dialog");
  expect(screen.getByRole("button", { name: "Dictate into Additional context" })).toBeInTheDocument();
  fireEvent.click(studioButton("Conversation Studio"));
  expect(screen.getByRole("button", { name: "Dictate into What you want to say" })).toBeInTheDocument();
  expect(screen.queryByTestId("dictate-cs-received")).toBeNull();
  fireEvent.change(screen.getByTestId("cs-received-input"), { target: { value: "Can you do Friday?" } });
  fireEvent.change(screen.getByTestId("cs-intent-input"), { target: { value: "No, Monday." } });
  fireEvent.click(screen.getByTestId("cs-generate-btn"));
  await screen.findByTestId("cs-reply-text");
  expect(screen.getByRole("button", { name: "Dictate into Refinement instruction" })).toBeInTheDocument();
});

// ---------- Recording lifecycle ----------

test("the privacy notice is shown before the first recording and recording needs an explicit start", async () => {
  await renderApp();
  fireEvent.click(screen.getByTestId("dictate-main-input"));
  expect(screen.getByTestId("dictation-privacy")).toHaveTextContent("sent to OpenAI");
  expect(screen.getByTestId("dictation-privacy")).toHaveTextContent("not on this device");
  expect(media.getUserMedia).not.toHaveBeenCalled();
  fireEvent.click(screen.getByTestId("dictation-start"));
  await screen.findByTestId("dictation-recording");
  expect(media.getUserMedia).toHaveBeenCalledTimes(1);
  expect(media.calls[0].video).toBe(false);
});

test("Writing Studio: record, stop, transcribe, edit and insert without generating", async () => {
  await renderApp();
  fireEvent.change(screen.getByTestId("main-input"), { target: { value: "Status update:" } });
  await startRecording("main-input");
  expect(screen.getByTestId("dictation-timer")).toHaveTextContent("0:00 / 1:30");
  fireEvent.click(screen.getByTestId("dictation-stop"));
  await screen.findByTestId("dictation-recorded");
  expect(media.liveTracks()).toEqual([]);
  expect(posts).toEqual([]); // stopping never uploads

  fireEvent.change(screen.getByTestId("dictation-language"), { target: { value: "hi-en" } });
  fireEvent.click(screen.getByTestId("dictation-transcribe"));
  await screen.findByTestId("dictation-review");
  const [upload] = postsTo("/api/dictation/transcribe");
  expect(upload.body).toBeInstanceOf(Blob);
  expect(upload.config.headers["Content-Type"]).toBe("audio/webm;codecs=opus");
  expect(upload.config.params).toEqual({ language: "hi-en" });

  expect(screen.getByTestId("dictation-transcript")).toHaveValue(RAW);
  expect(screen.getByTestId("dictation-spoken-corrections")).toHaveTextContent("actually seventy-five");
  setTranscript("We completed 75 interviews today and cannot commit to Friday.");
  expect(screen.getByTestId("dictation-raw")).toHaveTextContent(RAW);
  fireEvent.click(screen.getByTestId("dictation-insert"));

  await waitFor(() => expect(screen.queryByTestId("dictation-dialog")).toBeNull());
  expect(screen.getByTestId("main-input")).toHaveValue(
    "Status update: We completed 75 interviews today and cannot commit to Friday.",
  );
  await waitFor(() => expect(screen.getByTestId("main-input")).toHaveFocus());
  expect(postsTo("/api/generate")).toEqual([]);
  expect(screen.getByTestId("dictation-announcer")).toHaveTextContent("Transcript inserted into Your text");
});

test("cancelling a recording releases the microphone, sends nothing and returns focus", async () => {
  await renderApp();
  fireEvent.change(screen.getByTestId("main-input"), { target: { value: "Keep me." } });
  await startRecording("main-input");
  fireEvent.click(screen.getByTestId("dictation-cancel"));
  await waitFor(() => expect(screen.queryByTestId("dictation-dialog")).toBeNull());
  expect(media.liveTracks()).toEqual([]);
  expect(posts).toEqual([]);
  expect(screen.getByTestId("main-input")).toHaveValue("Keep me.");
  await waitFor(() => expect(screen.getByTestId("dictate-main-input")).toHaveFocus());
});

test("Escape cancels the session without changing the field", async () => {
  await renderApp();
  await startRecording("main-input");
  fireEvent.keyDown(dialog(), { key: "Escape" });
  await waitFor(() => expect(screen.queryByTestId("dictation-dialog")).toBeNull());
  expect(media.liveTracks()).toEqual([]);
});

test("a denied microphone permission shows an actionable error and keeps the text", async () => {
  uninstallFakeMedia();
  media = installFakeMedia({ permission: "deny" });
  await renderApp();
  fireEvent.change(screen.getByTestId("main-input"), { target: { value: "Unchanged" } });
  fireEvent.click(screen.getByTestId("dictate-main-input"));
  fireEvent.click(screen.getByTestId("dictation-start"));
  expect(await screen.findByTestId("dictation-error")).toHaveTextContent("blocked or dismissed");
  expect(screen.getByTestId("main-input")).toHaveValue("Unchanged");
  expect(posts).toEqual([]);
});

test("cancelling while the permission prompt is open releases a late grant", async () => {
  uninstallFakeMedia();
  media = installFakeMedia({ permission: "deferred" });
  await renderApp();
  fireEvent.click(screen.getByTestId("dictate-main-input"));
  fireEvent.click(screen.getByTestId("dictation-start"));
  await screen.findByTestId("dictation-requesting");
  fireEvent.click(screen.getByTestId("dictation-cancel"));
  await act(async () => { media.grant(); });
  expect(media.streams).toHaveLength(1);
  expect(media.liveTracks()).toEqual([]);
  expect(media.recorders).toHaveLength(0);
  expect(screen.queryByTestId("dictation-dialog")).toBeNull();
});

test("the recording time limit stops recording, keeps it, and does not upload it", async () => {
  await renderApp();
  jest.useFakeTimers();
  fireEvent.click(screen.getByTestId("dictate-main-input"));
  fireEvent.click(screen.getByTestId("dictation-start"));
  await act(async () => {});
  expect(screen.getByTestId("dictation-recording")).toBeInTheDocument();
  act(() => { jest.advanceTimersByTime(12_000); });
  expect(screen.getByTestId("dictation-timer")).toHaveTextContent("0:12 / 1:30");
  act(() => { jest.advanceTimersByTime(78_000); });
  expect(screen.getByTestId("dictation-stop-reason")).toHaveTextContent("1:30 limit");
  expect(screen.getByTestId("dictation-transcribe")).toBeEnabled();
  expect(posts).toEqual([]);
  expect(media.liveTracks()).toEqual([]);
});

test("the recording size limit stops recording and keeps it", async () => {
  await renderApp();
  await startRecording("main-input");
  act(() => { media.recorder().push(2_800_000); });
  expect(await screen.findByTestId("dictation-stop-reason")).toHaveTextContent("size limit");
  expect(posts).toEqual([]);
});

test("switching studio while recording stops the microphone and uploads nothing", async () => {
  await renderApp();
  await startRecording("main-input");
  // The modal hides the page from assistive technology and covers the switch...
  expect(screen.queryByRole("group", { name: "Workspace" })).toBeNull();
  // ...but a switch that happens anyway must still be safe.
  fireEvent.click(screen.getByTestId("studio-conversation"));
  expect(await screen.findByTestId("dictation-stop-reason")).toHaveTextContent("switched studio");
  expect(media.liveTracks()).toEqual([]);
  expect(posts).toEqual([]);
});

test("hiding the page while recording stops the microphone", async () => {
  await renderApp();
  await startRecording("main-input");
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "hidden" });
  act(() => { document.dispatchEvent(new Event("visibilitychange")); });
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
  expect(await screen.findByTestId("dictation-stop-reason")).toHaveTextContent("page was hidden");
  expect(media.liveTracks()).toEqual([]);
});

test("a disconnected microphone stops the recording and keeps it", async () => {
  await renderApp();
  await startRecording("main-input");
  act(() => { media.streams[0].tracks[0].end(); });
  expect(await screen.findByTestId("dictation-stop-reason")).toHaveTextContent("stopped unexpectedly");
});

test("a request that disables the field stops recording", async () => {
  axios.post.mockImplementation((url, body, config) => {
    posts.push({ url, body, config });
    return new Promise(() => {}); // generation never finishes in this test
  });
  await renderApp();
  fireEvent.change(screen.getByTestId("main-input"), { target: { value: "Draft" } });
  await startRecording("main-input");
  fireEvent.click(screen.getByTestId("generate-btn"));
  expect(await screen.findByTestId("dictation-stop-reason")).toHaveTextContent("field became busy");
  expect(media.liveTracks()).toEqual([]);
});

test("a second start is ignored while a session is open", async () => {
  await renderApp();
  await startRecording("main-input");
  fireEvent.click(screen.getByTestId("dictate-main-input"));
  fireEvent.click(screen.getByTestId("dictate-context-input"));
  expect(media.getUserMedia).toHaveBeenCalledTimes(1);
  expect(screen.getByTestId("dictate-context-input")).toBeDisabled();
});

test("unmounting the app releases the microphone", async () => {
  const { unmount } = await renderApp();
  await startRecording("main-input");
  unmount();
  expect(media.liveTracks()).toEqual([]);
});

test("resetting the conversation cancels dictation into it", async () => {
  await renderApp();
  fireEvent.click(studioButton("Conversation Studio"));
  fireEvent.change(screen.getByTestId("cs-intent-input"), { target: { value: "Something" } });
  await startRecording("cs-intent");
  fireEvent.click(screen.getByTestId("cs-reset-btn"));
  await waitFor(() => expect(screen.queryByTestId("dictation-dialog")).toBeNull());
  expect(media.liveTracks()).toEqual([]);
  expect(posts).toEqual([]);
});

// ---------- Transcription requests ----------

test("a late transcription after cancelling is ignored", async () => {
  const pending = deferred();
  transcribeResult = () => pending.promise;
  await renderApp();
  fireEvent.change(screen.getByTestId("main-input"), { target: { value: "Before" } });
  await startRecording("main-input");
  fireEvent.click(screen.getByTestId("dictation-stop"));
  await screen.findByTestId("dictation-recorded");
  fireEvent.click(screen.getByTestId("dictation-transcribe"));
  await screen.findByTestId("dictation-transcribing");
  const { signal } = postsTo("/api/dictation/transcribe")[0].config;
  fireEvent.click(screen.getByTestId("dictation-cancel"));
  expect(signal.aborted).toBe(true);
  await act(async () => { pending.resolve({ data: { transcript: "Late text", mock: false } }); });
  expect(screen.queryByTestId("dictation-dialog")).toBeNull();
  expect(screen.getByTestId("main-input")).toHaveValue("Before");
});

test("transcription consent: both submission buttons prevent repeated Space but allow fresh keys", async () => {
  transcribeResult = () => Promise.reject({ response: { status: 504 } });
  await renderApp();
  await startRecording("main-input");
  fireEvent.click(screen.getByTestId("dictation-stop"));
  for (const id of ["dictation-transcribe", "dictation-retry"]) {
    const button = await screen.findByTestId(id);
    expect(fireEvent.keyDown(button, { key: " ", repeat: true })).toBe(false);
    expect(fireEvent.keyDown(button, { key: " " })).toBe(true);
    expect(fireEvent.keyDown(button, { key: "Tab", repeat: true })).toBe(true);
    if (id === "dictation-transcribe") fireEvent.click(button);
  }
  expect(postsTo("/api/dictation/transcribe")).toHaveLength(1);
});

test("transcription consent: two activations before React commits start only one request", async () => {
  const pending = deferred();
  transcribeResult = () => pending.promise;
  await renderApp();
  await startRecording("main-input");
  fireEvent.click(screen.getByTestId("dictation-stop"));
  const submit = await screen.findByTestId("dictation-transcribe");
  act(() => {
    submit.click();
    submit.click();
  });
  expect(postsTo("/api/dictation/transcribe")).toHaveLength(1);
  await act(async () => { pending.resolve({ data: { transcript: "Only once." } }); });
  expect(screen.getByTestId("dictation-transcript")).toHaveValue("Only once.");
});

test.each(["success", "failure"])("transcription consent: late %s cannot affect a newer request", async (outcome) => {
  const old = deferred();
  const current = deferred();
  await renderApp();
  for (const request of [old, current]) {
    transcribeResult = () => request.promise;
    await startRecording("main-input");
    fireEvent.click(screen.getByTestId("dictation-stop"));
    fireEvent.click(await screen.findByTestId("dictation-transcribe"));
    await screen.findByTestId("dictation-transcribing");
    if (request === old) fireEvent.click(screen.getByTestId("dictation-close"));
  }
  const uploads = postsTo("/api/dictation/transcribe");
  expect(uploads).toHaveLength(2);
  expect(uploads[0].config.signal.aborted).toBe(true);
  await act(async () => {
    if (outcome === "success") old.resolve({ data: { transcript: "Stale text." } });
    else old.reject({ response: TRANSCRIPTION_CAP });
  });
  expect(screen.getByTestId("dictation-transcribing")).toBeVisible();
  expect(screen.getByTestId("dictation-announcer")).toHaveTextContent("Transcribing your recording.");
  expect(uploads[1].config.signal.aborted).toBe(false);
  fireEvent.click(screen.getByTestId("dictation-cancel"));
  expect(uploads[1].config.signal.aborted).toBe(true);
  await act(async () => { current.resolve({ data: { transcript: "Also cancelled." } }); });
  expect(screen.getByTestId("dictation-announcer")).toHaveTextContent("Dictation cancelled.");
  transcribeResult = () => Promise.resolve({ data: { transcript: "New session." } });
  await recordAndTranscribe("main-input");
  expect(screen.getByTestId("dictation-transcript")).toHaveValue("New session.");
  expect(postsTo("/api/dictation/transcribe")).toHaveLength(3);
});

test("a failed transcription keeps the recording for a retry", async () => {
  transcribeResult = () => Promise.reject({ response: { status: 504, data: { detail: "Transcription took too long. Please try again." } } });
  await renderApp();
  await startRecording("main-input");
  fireEvent.click(screen.getByTestId("dictation-stop"));
  await screen.findByTestId("dictation-recorded");
  fireEvent.click(screen.getByTestId("dictation-transcribe"));
  expect(await screen.findByTestId("dictation-error")).toHaveTextContent("took too long");
  transcribeResult = () => Promise.resolve({ data: { transcript: "Second try.", mock: false } });
  fireEvent.click(screen.getByTestId("dictation-retry"));
  expect(await screen.findByTestId("dictation-transcript")).toHaveValue("Second try.");
  expect(postsTo("/api/dictation/transcribe")).toHaveLength(2);
});

test("an over-long transcript is rejected whole: nothing inserted, no paid re-send offered", async () => {
  const detail = "The transcript is longer than WriteWise can review at once (more than 5,000 characters), so none of it was used and nothing was inserted. Record a shorter clip.";
  transcribeResult = () => Promise.reject({ response: { status: 422, data: { detail } } });
  await renderApp();
  fireEvent.change(screen.getByTestId("main-input"), { target: { value: "Typed before" } });
  await startRecording("main-input");
  fireEvent.click(screen.getByTestId("dictation-stop"));
  await screen.findByTestId("dictation-recorded");
  fireEvent.click(screen.getByTestId("dictation-transcribe"));
  expect(await screen.findByTestId("dictation-error")).toHaveTextContent("none of it was used");
  expect(screen.queryByTestId("dictation-retry")).toBeNull();
  expect(screen.getByTestId("dictation-record-again")).toBeInTheDocument();
  expect(screen.getByTestId("main-input")).toHaveValue("Typed before");
});

const TRANSCRIPTION_CAP = { status: 429, data: { detail: "The live transcription limit for this server session has been reached, so nothing was sent. Your text has not changed.", limit_reached: "transcription" } };
const CLEANUP_CAP = { status: 429, data: { detail: "The live cleanup limit for this server session has been reached, so nothing was sent. Your text has not changed.", limit_reached: "cleanup" } };

test("a spent transcription cap offers neither a re-send nor a new recording, and disables the microphones", async () => {
  transcribeResult = () => Promise.reject({ response: TRANSCRIPTION_CAP });
  await renderApp();
  fireEvent.change(screen.getByTestId("main-input"), { target: { value: "Typed before" } });
  await startRecording("main-input");
  fireEvent.click(screen.getByTestId("dictation-stop"));
  await screen.findByTestId("dictation-recorded");
  fireEvent.click(screen.getByTestId("dictation-transcribe"));
  expect(await screen.findByTestId("dictation-error")).toHaveTextContent("limit for this server session");
  expect(screen.queryByTestId("dictation-retry")).toBeNull();
  expect(screen.queryByTestId("dictation-record-again")).toBeNull();
  fireEvent.click(screen.getByTestId("dictation-cancel")); // Close still works
  await waitFor(() => expect(screen.queryByTestId("dictation-dialog")).toBeNull());
  expect(screen.getByTestId("main-input")).toHaveValue("Typed before");
  for (const id of ["main-input", "context-input"]) {
    const mic = screen.getByTestId(`dictate-${id}`);
    expect(mic).toBeDisabled();
    expect(mic).toHaveAttribute("title", "Dictation limit reached for this server session");
    expect(mic.getAttribute("aria-label")).toContain("unavailable: the dictation limit for this server session has been reached");
  }
});

test("a provider rate limit (no session-cap marker) is temporary: the recording can be sent again", async () => {
  let calls = 0;
  transcribeResult = () => {
    calls += 1;
    return calls === 1
      ? Promise.reject({ response: { status: 429, data: { detail: "Transcription is busy right now. Please try again in a moment." } } })
      : Promise.resolve({ data: { transcript: "Second try.", mock: false } });
  };
  await renderApp();
  await startRecording("main-input");
  fireEvent.click(screen.getByTestId("dictation-stop"));
  await screen.findByTestId("dictation-recorded");
  fireEvent.click(screen.getByTestId("dictation-transcribe"));
  expect(await screen.findByTestId("dictation-error")).toHaveTextContent("busy right now");
  fireEvent.click(screen.getByTestId("dictation-retry"));
  expect(await screen.findByTestId("dictation-transcript")).toHaveValue("Second try.");
  fireEvent.click(screen.getByTestId("dictation-cancel"));
  await waitFor(() => expect(screen.queryByTestId("dictation-dialog")).toBeNull());
  expect(screen.getByTestId("dictate-context-input")).toBeEnabled(); // not treated as a spent cap
});

test("a spent cleanup cap removes only the cleanup action; review, editing, insertion and dictation continue", async () => {
  await renderApp();
  await recordAndTranscribe("main-input");
  axios.post.mockImplementationOnce(() => Promise.reject({ response: CLEANUP_CAP }));
  fireEvent.click(screen.getByTestId("dictation-cleanup"));
  expect(await screen.findByTestId("dictation-cleanup-error")).toHaveTextContent("cleanup limit for this server session");
  expect(screen.queryByTestId("dictation-cleanup")).toBeNull();
  expect(screen.getByTestId("dictation-cleanup-unavailable")).toHaveTextContent("You can still edit and use the transcript");
  setTranscript("Edited after the cap.");
  expect(screen.getByTestId("dictation-cancel")).toBeEnabled();
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("main-input")).toHaveValue("Edited after the cap."));
  // Transcription is independent: a new dictation still works, and still offers no cleanup.
  const mic = screen.getByTestId("dictate-context-input");
  expect(mic).toBeEnabled();
  await recordAndTranscribe("context-input");
  expect(screen.queryByTestId("dictation-cleanup")).toBeNull();
  expect(screen.getByTestId("dictation-cleanup-unavailable")).toBeInTheDocument();
});

test("a temporary cleanup failure keeps the cleanup action available for a later try", async () => {
  await renderApp();
  await recordAndTranscribe("main-input");
  axios.post.mockImplementationOnce(() => Promise.reject({ response: { status: 429, data: { detail: "WriteWise is busy right now. Please try again in a moment. Your original transcript is unchanged." } } }));
  fireEvent.click(screen.getByTestId("dictation-cleanup"));
  expect(await screen.findByTestId("dictation-cleanup-error")).toHaveTextContent("busy right now");
  expect(screen.getByTestId("dictation-cleanup")).toBeEnabled();
  expect(screen.queryByTestId("dictation-cleanup-unavailable")).toBeNull();
});

test("a second Start click while permission is pending asks for the microphone only once", async () => {
  uninstallFakeMedia();
  media = installFakeMedia({ permission: "deferred" });
  await renderApp();
  fireEvent.click(screen.getByTestId("dictate-main-input"));
  const start = screen.getByTestId("dictation-start");
  // Both clicks land before React re-renders, so the second one reaches the handler.
  act(() => {
    start.click();
    start.click();
  });
  await act(async () => { media.grant(); });
  expect(media.getUserMedia).toHaveBeenCalledTimes(1);
  expect(await screen.findByTestId("dictation-recording")).toBeInTheDocument();
});

test("the privacy notice avoids absolute storage claims and explains provider handling", async () => {
  await renderApp();
  fireEvent.click(screen.getByTestId("dictate-main-input"));
  const notice = screen.getByTestId("dictation-privacy");
  expect(notice).toHaveTextContent("does not intentionally save your recordings or transcripts");
  expect(notice).toHaveTextContent("own data-use and retention policies");
  expect(notice).toHaveTextContent("Text redaction cannot protect audio");
  // One provider since Phase 3: both the audio and the optional cleanup text go to OpenAI.
  expect(notice).toHaveTextContent("not the audio, to OpenAI");
  expect(notice).toHaveTextContent("review, and can edit, the text before anything is inserted");
  expect(notice).not.toHaveTextContent(/anthropic|claude/i);
  expect(notice).not.toHaveTextContent(/nothing is (saved|stored)|does not store|zero retention|encrypted/i);
  expect(screen.queryByTestId("dictation-privacy-demo")).toBeNull();
});

test("in demo mode the notice says recordings are discarded and no service is called", async () => {
  axios.get.mockImplementation(() => Promise.resolve({ data: { ...STATUS, mock: true } }));
  await renderApp();
  fireEvent.click(screen.getByTestId("dictate-main-input"));
  expect(screen.getByTestId("dictation-privacy-demo")).toHaveTextContent("discards them. No speech or AI service is called");
});

test("an empty transcript is reported instead of opening an empty review", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: "   ", mock: false } });
  await renderApp();
  await recordAndTranscribe("main-input").catch(() => {});
  expect(await screen.findByTestId("dictation-error")).toHaveTextContent("No speech was recognised");
});

// ---------- Insertion ----------

test("the transcript goes in at the cursor the user left in the field", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: "there", mock: false } });
  await renderApp();
  const field = screen.getByTestId("main-input");
  fireEvent.change(field, { target: { value: "Hello world" } });
  field.focus();
  field.setSelectionRange(5, 5);
  await recordAndTranscribe("main-input");
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(field).toHaveValue("Hello there world"));
});

test("selected text is replaced only when the user chooses to", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: "there", mock: false } });
  await renderApp();
  const field = screen.getByTestId("main-input");
  fireEvent.change(field, { target: { value: "Hello world" } });
  field.focus();
  field.setSelectionRange(6, 11);
  await recordAndTranscribe("main-input");
  fireEvent.click(screen.getByTestId("dictation-replace"));
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(field).toHaveValue("Hello there"));
});

test("if the field changed during dictation, the transcript is appended and nothing is overwritten", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: "Added.", mock: false } });
  await renderApp();
  const field = screen.getByTestId("main-input");
  fireEvent.change(field, { target: { value: "Hello world" } });
  field.focus();
  field.setSelectionRange(0, 0);
  await recordAndTranscribe("main-input");
  fireEvent.change(field, { target: { value: "Hello world, edited meanwhile" } });
  expect(await screen.findByTestId("dictation-changed")).toBeInTheDocument();
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(field).toHaveValue("Hello world, edited meanwhile Added."));
});

test("an over-limit transcript cannot be inserted until it is shortened, and is never truncated", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: "word ".repeat(420).trim(), mock: false } });
  await renderApp();
  const context = screen.getByTestId("context-input");
  await recordAndTranscribe("context-input");
  const length = "word ".repeat(420).trim().length; // 2,099
  expect(screen.getByTestId("dictation-capacity")).toHaveTextContent(`${(length - 2000).toLocaleString("en-US")} over the 2,000-character limit`);
  expect(screen.getByTestId("dictation-insert")).toBeDisabled();
  expect(screen.getByTestId("dictation-transcript").value).toHaveLength(length);
  setTranscript("Short and formal.");
  expect(screen.getByTestId("dictation-insert")).toBeEnabled();
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(context).toHaveValue("Short and formal."));
});

test("cancelling the review leaves the field exactly as it was", async () => {
  await renderApp();
  fireEvent.change(screen.getByTestId("main-input"), { target: { value: "Original text" } });
  await recordAndTranscribe("main-input");
  fireEvent.click(screen.getByTestId("dictation-cancel"));
  await waitFor(() => expect(screen.queryByTestId("dictation-dialog")).toBeNull());
  expect(screen.getByTestId("main-input")).toHaveValue("Original text");
});

test("the single-line context field gets spaces instead of line breaks", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: "Formal tone.\nMention Monday.", mock: false } });
  await renderApp();
  await recordAndTranscribe("context-input");
  expect(screen.getByTestId("dictation-single-line")).toBeInTheDocument();
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("context-input")).toHaveValue("Formal tone. Mention Monday."));
});

test("Hindi transcripts are inserted unchanged", async () => {
  const hindi = "हम शुक्रवार तक वादा नहीं कर सकते।";
  transcribeResult = () => Promise.resolve({ data: { transcript: hindi, mock: false } });
  await renderApp();
  await recordAndTranscribe("main-input");
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("main-input")).toHaveValue(hindi));
});

test("Conversation intention: a possible spoken correction must be confirmed before use", async () => {
  await renderApp();
  fireEvent.click(studioButton("Conversation Studio"));
  await recordAndTranscribe("cs-intent");
  expect(screen.getByTestId("dictation-insert")).toBeDisabled();
  fireEvent.click(screen.getByTestId("dictation-confirm-corrections"));
  expect(screen.getByTestId("dictation-insert")).toBeEnabled();
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("cs-intent-input")).toHaveValue(RAW));
  expect(postsTo("/api/conversation/turn")).toEqual([]);
});

// ---------- Stage A live findings (16 Dec 2026): a correction lost by speech recognition ----------

// Returned by gpt-transcribe for a script containing "No, wait"; recognised as "I know it".
const STAGE_A_TEST_2 =
  "We will finish this by Friday. I know it. We cannot commit to the Friday. So because request an extension " +
  "until Monday, please do not guarantee completion by Monday, please keep the response professional and diplomatic.";
const STAGE_A_TEST_1 =
  "Hello, we completed 70 interviews today. Actually, sorry, we completed 75 interviews. The incident rate is " +
  "quite low, and our team is actively monitoring field progress.";

async function reviewInIntent(transcript) {
  transcribeResult = () => Promise.resolve({ data: { transcript, mock: false } });
  await renderApp();
  fireEvent.click(studioButton("Conversation Studio"));
  fireEvent.change(screen.getByTestId("cs-received-input"), { target: { value: "Can you confirm Friday?" } });
  await recordAndTranscribe("cs-intent");
}

test("Stage A Test 2: an unresolved conflict blocks insertion; there is no generic checkbox for it", async () => {
  await reviewInIntent(STAGE_A_TEST_2);
  expect(screen.queryByTestId("dictation-spoken-corrections")).toBeNull(); // the phrase was lost
  const conflict = screen.getByTestId("dictation-conflict");
  expect(conflict).toHaveTextContent('Friday: "We will finish this by Friday." but "We cannot commit to the Friday."');
  expect(screen.getAllByTestId("dictation-conflict")).toHaveLength(1); // Monday is only ruled out: no conflict
  expect(screen.getByTestId("dictation-conflicts")).toHaveTextContent("Conflicting commitments to resolve.");
  expect(screen.queryByTestId("dictation-confirm-corrections")).toBeNull();
  const insert = screen.getByTestId("dictation-insert");
  expect(insert).toBeDisabled();
  expect(screen.getByTestId("dictation-insert-reason")).toHaveTextContent("resolve the conflicting commitment");
  fireEvent.click(insert); // a disabled button does nothing
  expect(screen.getByTestId("cs-intent-input")).toHaveValue("");
  expect(screen.getByTestId("dictation-raw")).toHaveTextContent(STAGE_A_TEST_2); // original kept
  expect(postsTo("/api/conversation/turn")).toEqual([]);
});

test("no checkbox or button can authorise a conflicting commitment; only the text can resolve it", async () => {
  await reviewInIntent(STAGE_A_TEST_2);
  const panel = screen.getByTestId("dictation-conflicts");
  expect(within(panel).queryAllByRole("checkbox")).toEqual([]);
  expect(panel).toHaveTextContent("A commitment left in this text can be promised on your behalf");
  // Every control in the panel only selects text; none of them enables insertion.
  for (const button of within(panel).getAllByRole("button")) {
    fireEvent.click(button);
    expect(screen.getByTestId("dictation-insert")).toBeDisabled();
  }
  expect(screen.getByTestId("dictation-transcript")).toHaveValue(STAGE_A_TEST_2); // nothing was removed
});

test("'Select' highlights the exact statement in the transcript without changing it", async () => {
  await reviewInIntent(STAGE_A_TEST_2);
  const area = screen.getByTestId("dictation-transcript");
  fireEvent.click(screen.getByTestId("dictation-select-commitment"));
  expect(area).toHaveFocus();
  expect(area.value.slice(area.selectionStart, area.selectionEnd)).toBe("We will finish this by Friday.");
  fireEvent.click(screen.getByTestId("dictation-select-refusal"));
  expect(area.value.slice(area.selectionStart, area.selectionEnd)).toBe("We cannot commit to the Friday.");
  expect(area).toHaveValue(STAGE_A_TEST_2);
});

test("clarifying how the statements relate, in the text, resolves the conflict", async () => {
  await reviewInIntent(STAGE_A_TEST_2);
  const clarified = "The client expects us to finish by Friday, but we cannot commit to the Friday. Please request an extension until Monday.";
  setTranscript(clarified);
  expect(screen.queryByTestId("dictation-conflicts")).toBeNull();
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("cs-intent-input")).toHaveValue(clarified));
  expect(screen.getByTestId("cs-received-input")).toHaveValue("Can you confirm Friday?");
  expect(postsTo("/api/conversation/turn")).toEqual([]); // nothing submitted
});

test("editing away one side of the conflict clears the warning and the need to confirm", async () => {
  await reviewInIntent(STAGE_A_TEST_2);
  expect(screen.getByTestId("dictation-insert")).toBeDisabled();
  const resolved = STAGE_A_TEST_2.replace("We will finish this by Friday. I know it. ", "");
  setTranscript(resolved);
  expect(screen.queryByTestId("dictation-conflicts")).toBeNull();
  expect(screen.queryByTestId("dictation-confirm")).toBeNull();
  expect(screen.getByTestId("dictation-insert")).toBeEnabled();
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("cs-intent-input")).toHaveValue(resolved));
});

test("after an edit the unedited recognised transcript is still available", async () => {
  await reviewInIntent(STAGE_A_TEST_2);
  setTranscript("We cannot commit to Friday.");
  expect(screen.getByTestId("dictation-raw")).toHaveTextContent(STAGE_A_TEST_2);
});

test("an edit that introduces a new conflict blocks insertion again", async () => {
  await reviewInIntent(STAGE_A_TEST_2);
  const resolved = STAGE_A_TEST_2.replace("We will finish this by Friday. I know it. ", "");
  setTranscript(resolved);
  expect(screen.getByTestId("dictation-insert")).toBeEnabled();
  setTranscript(`${resolved} We guarantee delivery on Tuesday. Do not guarantee delivery on Tuesday.`);
  expect(screen.getByTestId("dictation-conflict")).toHaveTextContent("Tuesday");
  expect(screen.getByTestId("dictation-insert")).toBeDisabled();
  expect(screen.getByTestId("dictation-insert-reason")).toHaveTextContent("by editing the transcript");
});

test("different deadlines without a conflict need no confirmation", async () => {
  await reviewInIntent("We cannot deliver by Friday, but we can deliver by Monday.");
  expect(screen.queryByTestId("dictation-conflicts")).toBeNull();
  expect(screen.queryByTestId("dictation-confirm")).toBeNull();
  expect(screen.getByTestId("dictation-insert")).toBeEnabled();
});

test("a correction phrase (acknowledge) and a conflict (resolve) are separate requirements", async () => {
  await reviewInIntent("We will finish by Friday, no wait, we cannot commit to Friday.");
  expect(screen.getByTestId("dictation-spoken-corrections")).toHaveTextContent("no wait");
  expect(screen.getByTestId("dictation-conflict")).toHaveTextContent("Friday");
  fireEvent.click(screen.getByTestId("dictation-confirm-corrections"));
  expect(screen.getByTestId("dictation-insert")).toBeDisabled(); // acknowledging does not resolve the conflict
  expect(screen.getByTestId("dictation-insert-reason")).toHaveTextContent("resolve the conflicting commitment");
  // The user edits to what they meant; the conflict and the correction phrase both go away.
  setTranscript("We cannot commit to Friday.");
  expect(screen.queryByTestId("dictation-conflicts")).toBeNull();
  expect(screen.queryByTestId("dictation-spoken-corrections")).toBeNull();
  expect(screen.getByTestId("dictation-insert")).toBeEnabled();
});

test("an acknowledgement of corrections is cleared when the corrections change", async () => {
  await reviewInIntent("We completed seventy, actually seventy-five interviews.");
  fireEvent.click(screen.getByTestId("dictation-confirm-corrections"));
  expect(screen.getByTestId("dictation-insert")).toBeEnabled();
  setTranscript("We completed seventy, actually seventy-five interviews. I mean eighty.");
  expect(screen.getByTestId("dictation-confirm-corrections")).not.toBeChecked();
  expect(screen.getByTestId("dictation-insert")).toBeDisabled();
  expect(screen.getByTestId("dictation-insert-reason")).toHaveTextContent("confirm that you have checked the possible corrections");
});

test("Writing Studio shows the conflict as a warning without requiring a decision", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: STAGE_A_TEST_2, mock: false } });
  await renderApp();
  await recordAndTranscribe("main-input");
  expect(screen.getByTestId("dictation-conflict")).toHaveTextContent("Friday");
  expect(screen.queryByTestId("dictation-select-commitment")).toBeNull();
  expect(screen.queryByTestId("dictation-confirm")).toBeNull();
  expect(screen.getByTestId("dictation-insert")).toBeEnabled();
});

test("Stage A Test 1: a corrected number shows the correction notice and no conflict", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: STAGE_A_TEST_1, mock: false } });
  await renderApp();
  fireEvent.change(screen.getByTestId("main-input"), { target: { value: "Status update:" } });
  await recordAndTranscribe("main-input");
  expect(screen.getByTestId("dictation-spoken-corrections")).toHaveTextContent("Actually, sorry, we completed 75");
  expect(screen.queryByTestId("dictation-conflicts")).toBeNull();
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("main-input")).toHaveValue(`Status update: ${STAGE_A_TEST_1}`));
  expect(postsTo("/api/generate")).toEqual([]);
});

test("Conversation refinement: dictation fills the box but never applies the change", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: "Make it shorter and do not mention Friday.", mock: false } });
  await renderApp();
  fireEvent.click(studioButton("Conversation Studio"));
  fireEvent.change(screen.getByTestId("cs-received-input"), { target: { value: "Can you do Friday?" } });
  fireEvent.change(screen.getByTestId("cs-intent-input"), { target: { value: "No, Monday." } });
  fireEvent.click(screen.getByTestId("cs-generate-btn"));
  await screen.findByTestId("cs-reply-text");
  await recordAndTranscribe("cs-instruction");
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("cs-instruction-input")).toHaveValue("Make it shorter and do not mention Friday."));
  expect(postsTo("/api/conversation/turn")).toHaveLength(1);
  expect(screen.getByTestId("cs-reply-text")).toHaveTextContent("Draft reply.");
});

test("a reviewed dictated instruction is sent as the user's own words, not as a suggestion", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: "Confirm we will finish by Monday.", mock: false } });
  await renderApp();
  fireEvent.click(studioButton("Conversation Studio"));
  fireEvent.change(screen.getByTestId("cs-received-input"), { target: { value: "Can you do Friday?" } });
  fireEvent.change(screen.getByTestId("cs-intent-input"), { target: { value: "No, Monday." } });
  fireEvent.click(screen.getByTestId("cs-generate-btn"));
  await screen.findByTestId("cs-reply-text");
  await recordAndTranscribe("cs-instruction");
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("cs-instruction-input")).toHaveValue("Confirm we will finish by Monday."));
  fireEvent.click(screen.getByTestId("cs-refine-btn"));
  await waitFor(() => expect(postsTo("/api/conversation/turn")).toHaveLength(2));
  const { body } = postsTo("/api/conversation/turn")[1];
  expect(body.instruction).toBe("Confirm we will finish by Monday.");
  expect(body).not.toHaveProperty("suggested_text");
});

test("dictation added to a suggestion does not turn the suggestion into the user's own words", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: "and keep it polite.", mock: false } });
  await renderApp();
  fireEvent.click(studioButton("Conversation Studio"));
  fireEvent.change(screen.getByTestId("cs-received-input"), { target: { value: "Can you do Friday?" } });
  fireEvent.change(screen.getByTestId("cs-intent-input"), { target: { value: "No, Monday." } });
  fireEvent.click(screen.getByTestId("cs-generate-btn"));
  await screen.findByTestId("cs-reply-text");
  fireEvent.click(screen.getByRole("button", { name: "Make it shorter" }));
  await recordAndTranscribe("cs-instruction");
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("cs-instruction-input").value).toContain("keep it polite"));
  fireEvent.click(screen.getByTestId("cs-refine-btn"));
  await waitFor(() => expect(postsTo("/api/conversation/turn")).toHaveLength(2));
  expect(postsTo("/api/conversation/turn")[1].body).toMatchObject({ suggested_text: "Make it shorter" });
});

test("insertion is blocked while the target's studio is not active", async () => {
  await renderApp();
  await recordAndTranscribe("main-input");
  fireEvent.click(screen.getByTestId("studio-conversation"));
  expect(await screen.findByTestId("dictation-blocked")).toHaveTextContent("Switch back to Writing Studio");
  expect(screen.getByTestId("dictation-insert")).toBeDisabled();
});

// ---------- Cleanup ----------

const CLEANED = "We completed seventy interviews actually seventy-five today and we can't promise Friday.";
const FROM = "seventy interviews actually seventy-five";
const at = (text, words) => ({ start: text.indexOf(words), end: text.indexOf(words) + words.length });
const suggestion = (transcript, cleaned, from, to, fields = {}) => ({
  id: "c1", original: from, proposed: to, reason: "Spoken correction.", category: "number",
  anchors: { original: at(transcript, from), cleaned: at(cleaned, from) }, ...fields,
});
const CLEANUP = {
  cleaned_transcript: CLEANED,
  review_notes: ["Check the date."],
  possible_corrections: [suggestion(RAW, CLEANED, FROM, "seventy-five interviews")],
  risk_flags: [],
  secrets_redacted: null,
  mock: false,
};

async function cleanUpWith(data) {
  axios.post.mockImplementationOnce((url, body, config) => {
    posts.push({ url, body, config });
    return Promise.resolve({ data });
  });
  fireEvent.click(screen.getByTestId("dictation-cleanup"));
  await screen.findByTestId("dictation-compare");
}
const chooseCleaned = () => fireEvent.click(screen.getByLabelText(/Cleaned version/));
const shownText = () => screen.getByTestId("dictation-transcript").value;

test("cleanup is optional, keeps the original, and applies a correction only when it is accepted", async () => {
  await renderApp();
  await recordAndTranscribe("main-input");
  expect(postsTo("/api/dictation/cleanup")).toEqual([]); // never automatic
  await cleanUpWith(CLEANUP);
  expect(postsTo("/api/dictation/cleanup")[0].body).toEqual({ transcript: RAW });
  expect(shownText()).toBe(RAW); // the original stays selected
  chooseCleaned();
  expect(shownText()).toBe(CLEANED);
  expect(screen.getByTestId("dictation-suggestion")).toHaveTextContent(`Change ${FROM}`);
  fireEvent.click(screen.getByTestId("dictation-accept"));
  expect(shownText()).toBe("We completed seventy-five interviews today and we can't promise Friday.");
  fireEvent.click(screen.getByTestId("dictation-accept")); // pressing it again takes the decision back
  expect(shownText()).toBe(CLEANED);
  fireEvent.click(screen.getByTestId("dictation-reject"));
  expect(shownText()).toBe(CLEANED);

  // The original version has its own suggestion and its own decision.
  fireEvent.click(screen.getByLabelText("Original transcript"));
  expect(shownText()).toBe(RAW);
  expect(screen.getByTestId("dictation-suggestion")).toHaveAttribute("data-status", "pending");
  fireEvent.click(screen.getByTestId("dictation-accept"));
  expect(shownText()).toBe("Um we completed seventy-five interviews today and we can't promise Friday.");
  chooseCleaned();
  expect(screen.getByTestId("dictation-suggestion")).toHaveAttribute("data-status", "rejected");
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("main-input")).toHaveValue(CLEANED));
  // One cleanup request in all: decisions are applied in the browser. Nothing was generated.
  expect(postsTo("/api/dictation/cleanup")).toHaveLength(1);
  expect(postsTo("/api/generate")).toEqual([]);
  expect(screen.getByTestId("dictation-announcer")).toHaveTextContent("Nothing was sent.");
});

test("a cleaned version that changed a number and a refusal is shown but cannot be chosen", async () => {
  await renderApp();
  await recordAndTranscribe("main-input");
  await cleanUpWith({ ...CLEANUP, cleaned_transcript: "We completed 75 interviews today and we promise Friday.", possible_corrections: [] });
  expect(screen.getByTestId("dictation-risk")).toHaveTextContent("cannot be used");
  expect(screen.getByTestId("dictation-risk")).toHaveTextContent("numbers, negations");
  expect(screen.getByLabelText(/Cleaned version/)).toBeDisabled();
  chooseCleaned();
  expect(shownText()).toBe(RAW);
});

test("a suggestion whose position does not fit the text is not offered", async () => {
  await renderApp();
  await recordAndTranscribe("main-input");
  await cleanUpWith({ ...CLEANUP, possible_corrections: [
    suggestion(RAW, CLEANED, FROM, "seventy-five interviews", { anchors: { original: { start: 0, end: 5 }, cleaned: { start: 3, end: 9000 } } }),
  ] });
  expect(screen.queryByTestId("dictation-suggestion")).toBeNull();
  chooseCleaned();
  expect(screen.queryByTestId("dictation-suggestion")).toBeNull();
  expect(shownText()).toBe(CLEANED);
});

test("with a redacted secret, corrections are offered in the cleaned version only", async () => {
  await renderApp();
  await recordAndTranscribe("main-input");
  const c = CLEANUP.possible_corrections[0];
  await cleanUpWith({ ...CLEANUP, secrets_redacted: 1, possible_corrections: [{ ...c, anchors: { ...c.anchors, original: null } }] });
  expect(screen.queryByTestId("dictation-suggestion")).toBeNull();
  expect(screen.getByTestId("dictation-suggestions-elsewhere")).toBeVisible();
  chooseCleaned();
  expect(screen.getByTestId("dictation-suggestion")).toBeVisible();
});

test("a correction that no longer fits the field is refused, never cut", async () => {
  await renderApp();
  const field = screen.getByTestId("context-input");
  const room = Number(field.getAttribute("maxlength"));
  const said = `${"a".repeat(room - 8)} six, no 6`;
  transcribeResult = () => Promise.resolve({ data: { transcript: said, mock: false } });
  await recordAndTranscribe("context-input");
  await cleanUpWith({ ...CLEANUP, cleaned_transcript: said, possible_corrections: [suggestion(said, said, "six, no 6", "six hundred and sixty")] });
  fireEvent.click(screen.getByTestId("dictation-accept"));
  expect(shownText()).toMatch(/six hundred and sixty$/);
  expect(screen.getByTestId("dictation-capacity")).toHaveTextContent("over the");
  expect(screen.getByTestId("dictation-insert")).toBeDisabled();
  fireEvent.click(screen.getByTestId("dictation-reject"));
  expect(shownText()).toBe(said);
});

test("a cleanup answer that arrives after it was stopped changes nothing", async () => {
  await renderApp();
  await recordAndTranscribe("main-input");
  const late = deferred();
  axios.post.mockImplementationOnce(() => late.promise);
  fireEvent.click(screen.getByTestId("dictation-cleanup"));
  expect(screen.getByTestId("dictation-transcript")).toBeDisabled(); // the source cannot change meanwhile
  fireEvent.click(screen.getByTestId("dictation-stop-cleanup"));
  setTranscript("My own text.");
  await act(async () => { late.resolve({ data: CLEANUP }); });
  expect(screen.queryByTestId("dictation-compare")).toBeNull();
  expect(shownText()).toBe("My own text.");
});

test("Conversation Studio: an accepted correction is checked again, and an earlier confirmation does not cover it", async () => {
  const said = "Actually the sample is small. We cannot commit to Friday. We can, sorry, we will finish by Monday, not Friday.";
  transcribeResult = () => Promise.resolve({ data: { transcript: said, mock: false } });
  await renderApp();
  fireEvent.click(studioButton("Conversation Studio"));
  await recordAndTranscribe("cs-intent");
  await cleanUpWith({ ...CLEANUP, cleaned_transcript: said, possible_corrections: [
    suggestion(said, said, "by Monday, not Friday", "by Friday", { category: "date" })] });
  fireEvent.click(screen.getByTestId("dictation-confirm-corrections"));
  expect(screen.getByTestId("dictation-insert")).toBeEnabled();
  fireEvent.click(screen.getByTestId("dictation-accept")); // a bad suggestion, accepted by mistake
  expect(screen.getByTestId("dictation-conflict")).toHaveTextContent("Friday");
  expect(screen.getByTestId("dictation-confirm-corrections")).not.toBeChecked();
  expect(screen.getByTestId("dictation-insert")).toBeDisabled();
  fireEvent.click(screen.getByTestId("dictation-reject"));
  expect(screen.queryByTestId("dictation-conflict")).toBeNull();
  expect(postsTo("/api/conversation/turn")).toEqual([]);
});

test("a failed cleanup keeps the original transcript usable", async () => {
  await renderApp();
  await recordAndTranscribe("main-input");
  axios.post.mockImplementationOnce(() => Promise.reject({ response: { status: 502, data: { detail: "Transcript cleanup returned an unexpected response. Your original transcript is unchanged." } } }));
  fireEvent.click(screen.getByTestId("dictation-cleanup"));
  expect(await screen.findByTestId("dictation-cleanup-error")).toHaveTextContent("original transcript is unchanged");
  expect(screen.getByTestId("dictation-transcript")).toHaveValue(RAW);
  expect(screen.getByTestId("dictation-insert")).toBeEnabled();
});

test("without a cleanup provider, transcription, review and insertion still work", async () => {
  axios.get.mockImplementation(() => Promise.resolve({ data: { ...STATUS, cleanup_available: false } }));
  await renderApp();
  await recordAndTranscribe("main-input");
  expect(screen.queryByTestId("dictation-cleanup")).toBeNull();
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("main-input")).toHaveValue(RAW));
});

test.each([
  [503, "Could not reach the AI service. Please try again. Your original transcript is unchanged."],
  [429, "WriteWise is busy right now. Please try again in a moment. Your original transcript is unchanged."],
])("cleanup unavailable (%i) keeps the transcript under review and insertable", async (status, detail) => {
  await renderApp();
  await recordAndTranscribe("main-input");
  setTranscript("Edited before cleanup.");
  axios.post.mockImplementationOnce(() => Promise.reject({ response: { status, data: { detail } } }));
  fireEvent.click(screen.getByTestId("dictation-cleanup"));
  expect(await screen.findByTestId("dictation-cleanup-error")).toHaveTextContent(detail);
  expect(screen.getByTestId("dictation-transcript")).toHaveValue("Edited before cleanup.");
  expect(screen.getByTestId("dictation-raw")).toHaveTextContent(RAW);
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("main-input")).toHaveValue("Edited before cleanup."));
});

test("when only cleanup is available, no microphone is offered (no new transcription possible)", async () => {
  axios.get.mockImplementation(() => Promise.resolve({ data: { ...STATUS, available: false, cleanup_available: true } }));
  render(<App />);
  await act(async () => {});
  expect(screen.queryByTestId("dictate-main-input")).toBeNull();
  expect(screen.queryByTestId("dictation-dialog")).toBeNull();
});

// ---------- Replay of the recorded Stage A live cleanup (no AI service is called) ----------

test("replay: the real Claude cleanup of the Stage A transcript is reviewable and cannot slip a conflict through", async () => {
  const live = stageALive.cleanup.response;
  await reviewInIntent(STAGE_A_TEST_2);
  axios.post.mockImplementationOnce((url, body, config) => {
    posts.push({ url, body, config });
    return Promise.resolve({ data: live });
  });
  fireEvent.click(screen.getByTestId("dictation-cleanup"));
  await screen.findByTestId("dictation-compare");
  expect(postsTo("/api/dictation/cleanup")[0].body).toEqual({ transcript: STAGE_A_TEST_2 });
  // The real notes and the real proposed correction are shown as returned.
  for (const note of live.review_notes) expect(screen.getByTestId("dictation-review-notes")).toHaveTextContent(note);
  expect(screen.getByTestId("dictation-corrections")).toHaveTextContent(live.possible_corrections[0].proposed);
  // The original stays selected and selectable; the cleaned version is editable.
  expect(screen.getByLabelText("Original transcript")).toBeChecked();
  fireEvent.click(screen.getByLabelText(/Cleaned version/));
  expect(screen.getByTestId("dictation-transcript")).toHaveValue(live.cleaned_transcript);
  // Claude kept both Friday statements as spoken, so the cleaned version still has the conflict.
  expect(screen.getByTestId("dictation-conflict")).toHaveTextContent("Friday");
  expect(screen.getByTestId("dictation-insert")).toBeDisabled();
  const resolved = "We cannot commit to Friday. Please request an extension until Monday. Please do not guarantee completion by Monday. Please keep the response professional and diplomatic.";
  setTranscript(resolved);
  expect(screen.queryByTestId("dictation-conflicts")).toBeNull();
  fireEvent.click(screen.getByLabelText("Original transcript"));
  expect(screen.getByTestId("dictation-transcript")).toHaveValue(STAGE_A_TEST_2);
  fireEvent.click(screen.getByLabelText(/Cleaned version/));
  expect(screen.queryByTestId("dictation-insert-reason")).toBeNull();
  expect(screen.getByTestId("dictation-insert")).toBeEnabled();
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("cs-intent-input")).toHaveValue(resolved));
  expect(postsTo("/api/conversation/turn")).toEqual([]);
});

test("OpenAI cleanup with no review notes (Phase 3.6, CL-01): the local conflict check still blocks insertion", async () => {
  // The cleanup returned live by gpt-6-luna for the Stage A transcript on 16 Dec 2026: light edits, both
  // Friday statements kept, and no review notes or corrections at all.
  const luna = {
    cleaned_transcript: "We will finish this by Friday. I know it. We cannot commit to Friday. So, because request an " +
      "extension until Monday, please do not guarantee completion by Monday. Please keep the response professional and diplomatic.",
    review_notes: [], possible_corrections: [], risk_flags: [], secrets_redacted: null, mock: false,
  };
  await reviewInIntent(STAGE_A_TEST_2);
  axios.post.mockImplementationOnce((url, body, config) => {
    posts.push({ url, body, config });
    return Promise.resolve({ data: luna });
  });
  fireEvent.click(screen.getByTestId("dictation-cleanup"));
  await screen.findByTestId("dictation-compare");
  expect(screen.getByLabelText("Original transcript")).toBeChecked();
  fireEvent.click(screen.getByLabelText(/Cleaned version/));
  expect(screen.getByTestId("dictation-transcript")).toHaveValue(luna.cleaned_transcript);
  // No AI note says so, but the app's own check finds the conflict and blocks insertion.
  expect(screen.getByTestId("dictation-conflict")).toHaveTextContent("Friday");
  expect(screen.getByTestId("dictation-insert")).toBeDisabled();
  // The original stays available.
  fireEvent.click(screen.getByLabelText("Original transcript"));
  expect(screen.getByTestId("dictation-transcript")).toHaveValue(STAGE_A_TEST_2);
  fireEvent.click(screen.getByLabelText(/Cleaned version/));
  // Resolving it in the text allows insertion; nothing is generated.
  const resolved = "We cannot commit to Friday. Please request an extension until Monday, but do not guarantee completion by Monday.";
  setTranscript(resolved);
  expect(screen.queryByTestId("dictation-conflicts")).toBeNull();
  expect(screen.getByTestId("dictation-insert")).toBeEnabled();
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("cs-intent-input")).toHaveValue(resolved));
  expect(postsTo("/api/conversation/turn")).toEqual([]);
});

// ---------- Stage 2: high-impact corrections and the application's own findings ----------

const HIGH = "Pay the blue bill only if signed, sorry, the red bill.";
const HIGH_FROM = "the blue bill only if signed, sorry, the red bill";
const highImpactCleanup = () => ({
  ...CLEANUP, cleaned_transcript: HIGH, review_notes: [],
  possible_corrections: [suggestion(HIGH, HIGH, HIGH_FROM, "the red bill", {
    category: "condition", also_removes: ["blue", "only", "if", "signed"], high_impact: ["condition"] })],
});

test("a high-impact correction is applied only after a second, explicit confirmation, and can be taken back", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: HIGH, mock: false } });
  await renderApp();
  await recordAndTranscribe("main-input");
  await cleanUpWith(highImpactCleanup());
  expect(screen.getByTestId("dictation-high-impact")).toHaveTextContent("a condition or limit");
  expect(screen.queryByTestId("dictation-confirm-impact")).toBeNull();

  // Accept opens the second step. Nothing is applied yet.
  fireEvent.click(screen.getByTestId("dictation-accept"));
  const step = screen.getByTestId("dictation-confirm-impact");
  expect(shownText()).toBe(HIGH);
  expect(screen.getByTestId("dictation-suggestion")).toHaveAttribute("data-status", "pending");
  expect(step).toHaveTextContent("Confirm this change of meaning");
  expect(step).toHaveTextContent("a condition or limit");
  expect(screen.getByTestId("dictation-confirm-original")).toHaveTextContent(HIGH_FROM);
  expect(screen.getByTestId("dictation-confirm-proposed")).toHaveTextContent("the red bill");
  expect(step).toHaveTextContent('"only", "if"');
  expect(screen.getByTestId("dictation-accept")).toHaveAttribute("aria-expanded", "true");
  // The keyboard lands on the safe choice.
  expect(screen.getByTestId("dictation-confirm-cancel")).toHaveFocus();

  // "Keep my words" closes the step, changes nothing and gives the focus back.
  fireEvent.click(screen.getByTestId("dictation-confirm-cancel"));
  expect(screen.queryByTestId("dictation-confirm-impact")).toBeNull();
  expect(shownText()).toBe(HIGH);
  expect(screen.getByTestId("dictation-accept")).toHaveFocus();

  // Escape leaves the step only: the dictation dialog stays open with the text as it was.
  fireEvent.click(screen.getByTestId("dictation-accept"));
  fireEvent.keyDown(screen.getByTestId("dictation-confirm-cancel"), { key: "Escape" });
  expect(screen.queryByTestId("dictation-confirm-impact")).toBeNull();
  expect(screen.getByTestId("dictation-review")).toBeVisible();
  expect(shownText()).toBe(HIGH);

  // Confirmed: applied, shown as accepted, and reversible like every other decision.
  fireEvent.click(screen.getByTestId("dictation-accept"));
  fireEvent.click(screen.getByTestId("dictation-confirm-accept"));
  expect(shownText()).toBe("Pay the red bill.");
  expect(screen.getByTestId("dictation-suggestion")).toHaveAttribute("data-status", "accepted");
  expect(screen.queryByTestId("dictation-confirm-impact")).toBeNull();
  fireEvent.click(screen.getByTestId("dictation-accept")); // pressing it again takes the decision back, with no question
  expect(shownText()).toBe(HIGH);
  expect(screen.queryByTestId("dictation-confirm-impact")).toBeNull();
  expect(postsTo("/api/dictation/cleanup")).toHaveLength(1);
});

test("an open confirmation never reaches the field: inserting uses the words as they stand", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: HIGH, mock: false } });
  await renderApp();
  await recordAndTranscribe("main-input");
  await cleanUpWith(highImpactCleanup());
  fireEvent.click(screen.getByTestId("dictation-accept"));
  expect(screen.getByTestId("dictation-confirm-impact")).toBeVisible();
  fireEvent.click(screen.getByTestId("dictation-insert"));
  await waitFor(() => expect(screen.getByTestId("main-input")).toHaveValue(HIGH));
});

test("rejecting a high-impact correction needs no confirmation, and an ordinary one is accepted with one click", async () => {
  transcribeResult = () => Promise.resolve({ data: { transcript: HIGH, mock: false } });
  await renderApp();
  await recordAndTranscribe("main-input");
  await cleanUpWith(highImpactCleanup());
  fireEvent.click(screen.getByTestId("dictation-accept"));
  fireEvent.click(screen.getByTestId("dictation-reject"));
  expect(screen.queryByTestId("dictation-confirm-impact")).toBeNull();
  expect(screen.getByTestId("dictation-suggestion")).toHaveAttribute("data-status", "rejected");
  expect(shownText()).toBe(HIGH);
});

test("the application's own findings about the transcript are shown apart from the AI's notes and its checks", async () => {
  await renderApp();
  await recordAndTranscribe("main-input");
  await cleanUpWith({ ...CLEANUP, review_notes: ["Check the date."], risk_flags: [
    { kind: "names", message: 'Two similar names are in the transcript: "Shah", "Shaw". Check that each one is the person you mean. Both are kept as they were said.' },
    { kind: "left_out", message: "The AI made 1 other change that could alter the meaning. They were left out; the text keeps your words." },
  ] });
  const own = screen.getByTestId("dictation-ambiguities");
  expect(own).toHaveTextContent("Places in your transcript to check");
  expect(own).toHaveTextContent('"Shah", "Shaw"');
  expect(own).toHaveTextContent("not by the AI");
  expect(own).not.toHaveTextContent("left out");
  expect(screen.getByTestId("dictation-risk")).toHaveTextContent("left out");
  expect(screen.getByTestId("dictation-risk")).not.toHaveTextContent("Shaw");
  expect(screen.getByTestId("dictation-review-notes")).toHaveTextContent("Check the date.");
  expect(screen.getByTestId("dictation-review-notes")).not.toHaveTextContent("Shaw");
});

test("an unsupported browser gets a clear message and no microphone request", async () => {
  uninstallFakeMedia();
  await renderApp();
  fireEvent.click(screen.getByTestId("dictate-main-input"));
  fireEvent.click(screen.getByTestId("dictation-start"));
  expect(await screen.findByTestId("dictation-error")).toHaveTextContent("does not support audio recording");
});
