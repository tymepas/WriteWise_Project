import { canTransition, currentText, initialState, reducer, TRANSITIONS, PHASES } from "@/lib/dictation/state";

const open = (state = initialState, sessionId = 1) =>
  reducer(state, { type: "OPEN", sessionId, targetId: "cs-intent", snapshot: { value: "", selection: null } });

function toReview(text = "We cannot promise Friday.") {
  let state = open();
  state = reducer(state, { type: "REQUEST_PERMISSION", sessionId: 1 });
  state = reducer(state, { type: "RECORDING", sessionId: 1 });
  state = reducer(state, { type: "RECORDED", sessionId: 1, recording: { bytes: 10, durationMs: 4000 } });
  state = reducer(state, { type: "TRANSCRIBE", sessionId: 1, nextRequestId: 7 });
  return reducer(state, { type: "TRANSCRIBED", sessionId: 1, requestId: 7, transcript: text });
}

test("every phase in the table is a known phase", () => {
  expect(Object.keys(TRANSITIONS).sort()).toEqual([...PHASES].sort());
  expect(canTransition("recording", "transcribing")).toBe(false);
  expect(canTransition("recorded", "transcribing")).toBe(true);
});

test("a recording never goes straight to transcription", () => {
  let state = open();
  state = reducer(state, { type: "REQUEST_PERMISSION", sessionId: 1 });
  state = reducer(state, { type: "RECORDING", sessionId: 1 });
  const after = reducer(state, { type: "TRANSCRIBE", sessionId: 1, nextRequestId: 1 });
  expect(after.phase).toBe("recording");
});

test("only one session can be open at a time", () => {
  const first = open();
  const second = reducer(first, { type: "OPEN", sessionId: 2, targetId: "main-input", snapshot: null });
  expect(second).toBe(first);
});

test("actions from an older session or request are ignored", () => {
  const state = toReview();
  expect(reducer(state, { type: "EDIT", sessionId: 0, text: "x" })).toBe(state);
  const cleaning = reducer(state, { type: "CLEAN", sessionId: 1, nextRequestId: 8 });
  const late = reducer(cleaning, { type: "CLEANED", sessionId: 1, requestId: 7, cleanup: { cleaned: "late" } });
  expect(late).toBe(cleaning);
});

test("a late transcription after cancel changes nothing", () => {
  let state = open();
  state = reducer(state, { type: "REQUEST_PERMISSION", sessionId: 1 });
  state = reducer(state, { type: "RECORDING", sessionId: 1 });
  state = reducer(state, { type: "RECORDED", sessionId: 1, recording: { bytes: 10, durationMs: 1 } });
  state = reducer(state, { type: "TRANSCRIBE", sessionId: 1, nextRequestId: 3 });
  state = reducer(state, { type: "CANCEL", sessionId: 1 });
  const late = reducer(state, { type: "TRANSCRIBED", sessionId: 1, requestId: 3, transcript: "late" });
  expect(late).toBe(state);
  expect(late.open).toBe(false);
  expect(late.raw).toBe("");
});

test("the raw transcript is kept while drafts are edited and a cleaned version is chosen", () => {
  let state = toReview("um we cannot promise friday");
  state = reducer(state, { type: "EDIT", sessionId: 1, text: "We cannot promise Friday." });
  state = reducer(state, { type: "CLEAN", sessionId: 1, nextRequestId: 9 });
  state = reducer(state, { type: "CLEANED", sessionId: 1, requestId: 9, cleanup: { cleaned: "We cannot promise Friday!" } });
  expect(state.raw).toBe("um we cannot promise friday");
  expect(currentText(state)).toBe("We cannot promise Friday.");
  state = reducer(state, { type: "CHOOSE", sessionId: 1, choice: "cleaned" });
  expect(currentText(state)).toBe("We cannot promise Friday!");
  state = reducer(state, { type: "CHOOSE", sessionId: 1, choice: "original" });
  expect(currentText(state)).toBe("We cannot promise Friday.");
});

test("a failed cleanup returns to review with the original intact", () => {
  let state = toReview("Keep this.");
  state = reducer(state, { type: "CLEAN", sessionId: 1, nextRequestId: 9 });
  state = reducer(state, { type: "CLEANUP_FAILED", sessionId: 1, requestId: 9, message: "Failed." });
  expect(state.phase).toBe("reviewing");
  expect(state.cleanupError).toBe("Failed.");
  expect(currentText(state)).toBe("Keep this.");
  expect(reducer(state, { type: "CHOOSE", sessionId: 1, choice: "cleaned" }).choice).toBe("original");
});

test("an error keeps the recording so it can be transcribed again", () => {
  let state = open();
  state = reducer(state, { type: "REQUEST_PERMISSION", sessionId: 1 });
  state = reducer(state, { type: "RECORDING", sessionId: 1 });
  state = reducer(state, { type: "RECORDED", sessionId: 1, recording: { bytes: 10, durationMs: 1 } });
  state = reducer(state, { type: "TRANSCRIBE", sessionId: 1, nextRequestId: 2 });
  state = reducer(state, { type: "ERROR", sessionId: 1, requestId: 2, message: "Timeout", retry: "transcribe" });
  expect(state.phase).toBe("error");
  expect(state.recording.bytes).toBe(10);
  expect(reducer(state, { type: "TRANSCRIBE", sessionId: 1, nextRequestId: 3 }).phase).toBe("transcribing");
});

test("inserting closes the session and clears its data", () => {
  const state = reducer(toReview(), { type: "INSERTED", sessionId: 1 });
  expect(state).toMatchObject({ open: false, phase: "idle", raw: "", recording: null });
});
