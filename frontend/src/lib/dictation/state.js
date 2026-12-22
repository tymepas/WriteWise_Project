// The Smart Dictation state machine. One session at a time for the whole app.
//
// Every action except OPEN carries the sessionId it belongs to, and requests carry a requestId.
// Actions from an older session or request, and transitions the table does not allow, are ignored,
// so a late response or a stopped recorder can never change a newer session.

import { decide, followEdit, placeSuggestions } from "./corrections";

export const PHASES = [
  "idle", "requesting_permission", "recording", "recorded", "transcribing",
  "reviewing", "cleaning", "error", "cancelled",
];

export const TRANSITIONS = {
  idle: ["requesting_permission", "error", "cancelled"],
  requesting_permission: ["recording", "error", "cancelled"],
  recording: ["recorded", "error", "cancelled"],
  recorded: ["requesting_permission", "transcribing", "error", "cancelled"],
  transcribing: ["reviewing", "error", "cancelled"],
  reviewing: ["cleaning", "cancelled", "idle"],
  cleaning: ["reviewing", "cancelled"],
  error: ["requesting_permission", "transcribing", "cancelled"],
  cancelled: [],
};

export const canTransition = (from, to) => TRANSITIONS[from]?.includes(to) ?? false;

export const initialState = {
  open: false,
  phase: "idle",
  sessionId: 0,
  requestId: 0,
  targetId: null,
  snapshot: null, // { value, selection } when dictation began
  recording: null, // { blob, mimeType, bytes, durationMs, reason }
  elapsedMs: 0,
  raw: "", // the transcript as recognised, never edited
  drafts: { original: "", cleaned: "" },
  choice: "original",
  cleanup: null, // { source, cleaned, notes, suggestions, corrections, flags, forbidden, mock, secretsRedacted }
  // Suggested corrections with their place in each version's current text, and the user's decisions.
  // Each version keeps its own, so switching back and forth loses nothing.
  suggestions: { original: [], cleaned: [] },
  cleanupError: null,
  mock: false,
  error: null, // { message, retry: "record" | "transcribe" | null }
};

function go(state, phase, changes = {}) {
  if (!canTransition(state.phase, phase)) return state;
  return { ...state, ...changes, phase };
}

export function reducer(state, action) {
  if (action.type === "OPEN") {
    if (state.open) return state; // one session at a time
    return {
      ...initialState,
      open: true,
      sessionId: action.sessionId,
      targetId: action.targetId,
      snapshot: action.snapshot,
    };
  }
  if (action.sessionId !== state.sessionId || !state.open) return state;
  if (action.requestId !== undefined && action.requestId !== state.requestId) return state;

  switch (action.type) {
    case "REQUEST_PERMISSION":
      return go(state, "requesting_permission", { recording: null, error: null, elapsedMs: 0 });
    case "RECORDING":
      return go(state, "recording", { elapsedMs: 0 });
    case "TICK":
      return state.phase === "recording" ? { ...state, elapsedMs: action.elapsedMs } : state;
    case "RECORDED":
      return go(state, "recorded", { recording: action.recording, elapsedMs: action.recording.durationMs });
    case "TRANSCRIBE":
      return go(state, "transcribing", { requestId: action.nextRequestId, error: null });
    case "TRANSCRIBED":
      return go(state, "reviewing", {
        raw: action.transcript,
        drafts: { original: action.transcript, cleaned: "" },
        choice: "original",
        mock: Boolean(action.mock),
        // The recording is no longer needed once a transcript exists.
        recording: null,
      });
    case "EDIT":
      return state.phase === "reviewing"
        ? {
          ...state,
          drafts: { ...state.drafts, [state.choice]: action.text },
          suggestions: {
            ...state.suggestions,
            [state.choice]: followEdit(state.suggestions[state.choice], state.drafts[state.choice], action.text),
          },
        }
        : state;
    case "DECIDE": {
      if (state.phase !== "reviewing") return state;
      const { text, list } = decide(state.drafts[state.choice], state.suggestions[state.choice], action.id, action.status,
        { confirmed: action.confirmed === true });
      return {
        ...state,
        drafts: { ...state.drafts, [state.choice]: text },
        suggestions: { ...state.suggestions, [state.choice]: list },
      };
    }
    case "CHOOSE":
      return state.phase === "reviewing" && (action.choice === "original" || (state.cleanup && !state.cleanup.forbidden?.length))
        ? { ...state, choice: action.choice }
        : state;
    case "CLEAN":
      return go(state, "cleaning", { requestId: action.nextRequestId, cleanupError: null });
    case "CLEANED":
      return go(state, "reviewing", {
        cleanup: action.cleanup,
        drafts: { ...state.drafts, cleaned: action.cleanup.cleaned },
        suggestions: {
          cleaned: placeSuggestions(action.cleanup.suggestions, "cleaned", action.cleanup.cleaned),
          // Only if the text is still exactly what was sent; otherwise the positions mean nothing.
          original: state.drafts.original === action.cleanup.source
            ? placeSuggestions(action.cleanup.suggestions, "original", state.drafts.original) : [],
        },
      });
    case "CLEANUP_FAILED":
      return go(state, "reviewing", { cleanupError: action.message });
    case "STOP_CLEANUP":
      return go(state, "reviewing", { requestId: action.nextRequestId });
    case "ERROR":
      return go(state, "error", { error: { message: action.message, retry: action.retry ?? null } });
    case "CANCEL":
      return state.phase === "cancelled" ? state : { ...initialState, sessionId: state.sessionId, requestId: state.requestId, phase: "cancelled" };
    case "INSERTED":
      return go(state, "idle", { ...initialState, sessionId: state.sessionId, requestId: state.requestId });
    default:
      return state;
  }
}

/** The text the user will insert: the selected version, as edited. */
export const currentText = (state) => state.drafts[state.choice] ?? "";
