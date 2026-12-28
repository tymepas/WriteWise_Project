import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useRef, useState } from "react";
import DictationDialog from "@/components/dictation/DictationDialog";
import { planInsertion, readSelection } from "@/lib/dictation/insertion";
import { forbiddenChanges, normalizeTranscript } from "@/lib/dictation/cleanup";
import {
  CancelledError, DEFAULT_LIMITS, RecordingSession, checkSupport, microphoneErrorMessage, unsupportedMessage,
} from "@/lib/dictation/recorder";
import { currentText, initialState, reducer } from "@/lib/dictation/state";
import {
  UNAVAILABLE, fetchStatus, isCancelled, limitReached, requestCleanup, requestErrorMessage, transcribe,
} from "@/lib/dictation/transcription";
import "@/components/dictation/Dictation.css";

const STUDIO_NAMES = { writing: "Writing Studio", conversation: "Conversation Studio" };

const NOOP = {
  available: false,
  cleanupAvailable: false,
  isOpen: false,
  phase: "idle",
  activeTargetId: null,
  open: () => {},
  register: () => () => {},
  notifyDisabled: () => {},
  notifyChanged: () => {},
  cancelTargets: () => {},
};

const DictationContext = createContext(NOOP);
export const useDictation = () => useContext(DictationContext);

/**
 * Decides whether and where the transcript can go right now. Read at render and again on click,
 * so a field that was edited, hidden or disabled meanwhile is never overwritten from a stale copy.
 */
export function insertionFor(state, target, activeStudio, replaceSelection) {
  const props = target?.current;
  const element = props?.getElement();
  let blocked = null;
  if (!props || !element || !element.isConnected) {
    blocked = "This field is no longer on the page, so the transcript cannot be inserted. Copy it, or cancel.";
  } else if (props.studio !== activeStudio) {
    blocked = `Switch back to ${STUDIO_NAMES[props.studio] || "the other studio"} to insert the transcript.`;
  } else if (props.disabled || element.disabled) {
    blocked = "The field is busy while a request runs. Wait for it to finish, then insert.";
  }
  const value = props ? props.getValue() : "";
  const changed = Boolean(state.snapshot) && value !== state.snapshot.value;
  const selection = changed ? null : state.snapshot?.selection ?? null;
  const plan = planInsertion({
    value,
    selection,
    text: currentText(state),
    multiline: props?.multiline ?? true,
    maxLength: props?.maxLength,
    replaceSelection: replaceSelection && !changed,
  });
  const hasSelection = Boolean(!changed && selection && selection.end > selection.start);
  return { ...plan, changed, blocked, hasSelection, selectionLength: hasSelection ? selection.end - selection.start : 0 };
}

/**
 * Owns the single Smart Dictation session for the whole app. Fields register a DictationControl;
 * the provider decides when the microphone may run and stops or cancels it when the studio changes,
 * the page is hidden, the field is disabled or removed, a conversation is reset, or the app unmounts.
 * No lifecycle event ever uploads audio or inserts text: those always need the user's click.
 */
export default function DictationProvider({ activeStudio, children, loadStatus = fetchStatus, env = window }) {
  const [status, setStatus] = useState(UNAVAILABLE);
  const [state, dispatch] = useReducer(reducer, initialState);
  const [language, setLanguage] = useState("auto");
  const [acknowledged, setAcknowledged] = useState(false);
  const [announcement, setAnnouncement] = useState("");
  const [replaceSelection, setReplaceSelection] = useState(false);
  // The review warnings the user confirmed (as a signature), or null. See TranscriptReview.
  const [correctionsChecked, setCorrectionsChecked] = useState(null);
  // Operations whose request cap the server reported as spent for this server session. Each is
  // tracked separately, so a spent transcription cap never disables cleanup, and the reverse.
  const [exhausted, setExhausted] = useState({ transcription: false, cleanup: false });
  // Bumped when the target field's value or disabled state changes, so the review re-checks it.
  const [, setTargetRevision] = useState(0);

  const stateRef = useRef(state);
  stateRef.current = state;
  const studioRef = useRef(activeStudio);
  studioRef.current = activeStudio;
  const targetsRef = useRef(new Map());
  const sessionRef = useRef(null);
  const abortRef = useRef(null);
  const countersRef = useRef({ session: 0, request: 0 });
  const focusAfterCloseRef = useRef(null);
  // Kept after the session closes, so focus can return to the microphone button that opened it.
  const lastTargetRef = useRef(null);
  if (state.open) lastTargetRef.current = state.targetId;

  const limits = useMemo(() => ({
    maxMs: (status.maxSeconds || DEFAULT_LIMITS.maxMs / 1000) * 1000,
    maxBytes: status.maxAudioBytes || DEFAULT_LIMITS.maxBytes,
  }), [status]);

  useEffect(() => {
    let live = true;
    Promise.resolve(loadStatus()).then((result) => {
      if (live && (result?.available || result?.cleanupAvailable)) setStatus(result);
    }).catch(() => {});
    return () => { live = false; };
  }, [loadStatus]);

  const releaseMicrophone = useCallback(() => {
    sessionRef.current?.cancel();
    sessionRef.current = null;
  }, []);

  const abortRequest = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
  }, []);

  const cancel = useCallback(() => {
    releaseMicrophone();
    abortRequest();
    const { open, sessionId } = stateRef.current;
    if (open) {
      dispatch({ type: "CANCEL", sessionId });
      setAnnouncement("Dictation cancelled. Your text was not changed.");
    }
  }, [releaseMicrophone, abortRequest]);

  const stopRecording = useCallback((reason = "user") => {
    sessionRef.current?.stop(reason);
  }, []);

  const startRecording = useCallback(async (sessionId) => {
    const support = checkSupport(env);
    if (!support.supported) {
      dispatch({ type: "ERROR", sessionId, message: unsupportedMessage(support.reason), retry: null });
      return;
    }
    // A second click before the first permission prompt or recording has finished is ignored, so the
    // browser never holds two microphone requests for one session.
    if (["requesting", "recording", "stopping"].includes(sessionRef.current?.state)) return;
    setAcknowledged(true);
    releaseMicrophone();
    dispatch({ type: "REQUEST_PERMISSION", sessionId });
    const session = new RecordingSession({
      ...limits,
      env,
      onStop: (recording) => {
        if (sessionRef.current === session) sessionRef.current = null;
        dispatch({ type: "RECORDED", sessionId, recording });
      },
      onError: (error) => {
        if (sessionRef.current === session) sessionRef.current = null;
        dispatch({ type: "ERROR", sessionId, message: microphoneErrorMessage(error), retry: "record" });
      },
    });
    sessionRef.current = session;
    try {
      await session.start();
      if (sessionRef.current !== session) {
        session.cancel();
        return;
      }
      dispatch({ type: "RECORDING", sessionId });
    } catch (error) {
      if (error instanceof CancelledError) return;
      if (sessionRef.current === session) sessionRef.current = null;
      dispatch({ type: "ERROR", sessionId, message: microphoneErrorMessage(error), retry: "record" });
    }
  }, [env, limits, releaseMicrophone]);

  const open = useCallback((targetId) => {
    if (stateRef.current.open) return; // one session at a time, and no duplicate starts
    if (exhausted.transcription) return; // nothing could be transcribed in this server session
    const target = targetsRef.current.get(targetId)?.current;
    if (!target || target.disabled) return;
    const element = target.getElement();
    const sessionId = ++countersRef.current.session;
    dispatch({
      type: "OPEN",
      sessionId,
      targetId,
      snapshot: { value: target.getValue(), selection: target.interacted() ? readSelection(element) : null },
    });
    setReplaceSelection(false);
    setCorrectionsChecked(null);
    focusAfterCloseRef.current = null;
    // The privacy notice is shown before the first recording on this page; after that the
    // microphone button itself is the explicit action that starts recording.
    if (acknowledged) startRecording(sessionId);
  }, [acknowledged, exhausted.transcription, startRecording]);

  const transcribeRecording = useCallback(async () => {
    const current = stateRef.current;
    const recording = current.recording;
    if (!recording || abortRef.current) return;
    if (current.phase !== "recorded" && !(current.phase === "error" && current.error?.retry === "transcribe")) return;
    if (!recording.bytes || recording.bytes > limits.maxBytes) return;
    // Claim the request synchronously, before React commits the phase change.
    const controller = new AbortController();
    abortRef.current = controller;
    const requestId = ++countersRef.current.request;
    const { sessionId } = current;
    dispatch({ type: "TRANSCRIBE", sessionId, nextRequestId: requestId });
    setAnnouncement("Transcribing your recording.");
    try {
      const result = await transcribe({
        blob: recording.blob, mimeType: recording.mimeType, language, signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      const text = normalizeTranscript(result.transcript);
      if (!text) {
        dispatch({ type: "ERROR", sessionId, requestId, message: "No speech was recognised. Record again and speak clearly into the microphone.", retry: "record" });
        return;
      }
      dispatch({ type: "TRANSCRIBED", sessionId, requestId, transcript: text, mock: result.mock });
      setAnnouncement("Transcript ready. Review it before inserting.");
    } catch (error) {
      if (controller.signal.aborted || isCancelled(error)) return;
      // Sending the same recording again makes sense after a server, network or timeout failure, or a
      // provider rate limit (all temporary). A rejected recording or an over-long transcript would just
      // repeat, so those offer "Record again". A spent session cap offers neither: nothing can be
      // transcribed until the server restarts, so recording again would only waste the user's time.
      const status = error?.response?.status;
      const capped = limitReached(error) === "transcription";
      if (capped) setExhausted((current) => ({ ...current, transcription: true }));
      const retry = capped ? null : !status || status >= 500 || status === 429 ? "transcribe" : "record";
      dispatch({
        type: "ERROR", sessionId, requestId, retry,
        message: requestErrorMessage(error, "Transcription failed. Your recording is kept, so you can try again."),
      });
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
    }
  }, [language, limits]);

  const cleanUp = useCallback(async () => {
    const current = stateRef.current;
    if (current.phase !== "reviewing") return;
    const source = normalizeTranscript(current.drafts.original);
    if (!source) return;
    const requestId = ++countersRef.current.request;
    const { sessionId } = current;
    dispatch({ type: "CLEAN", sessionId, nextRequestId: requestId });
    setAnnouncement("Cleaning up the transcript.");
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const result = await requestCleanup({ transcript: source, signal: controller.signal });
      const forbidden = forbiddenChanges(source, result.cleaned);
      dispatch({ type: "CLEANED", sessionId, requestId, cleanup: { ...result, source, forbidden } });
      setAnnouncement(forbidden.length
        ? "The cleaned version changed important details, so it is not offered. Your transcript is unchanged."
        : `Cleaned version ready.${result.suggestions.length ? ` ${result.suggestions.length} suggested ${result.suggestions.length === 1 ? "correction" : "corrections"} to decide.` : ""}`);
    } catch (error) {
      if (isCancelled(error)) return;
      if (limitReached(error) === "cleanup") setExhausted((current) => ({ ...current, cleanup: true }));
      dispatch({
        type: "CLEANUP_FAILED", sessionId, requestId,
        message: requestErrorMessage(error, "Transcript cleanup failed. Your original transcript is unchanged."),
      });
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
    }
  }, []);

  const stopCleanup = useCallback(() => {
    abortRequest();
    const requestId = ++countersRef.current.request;
    dispatch({ type: "STOP_CLEANUP", sessionId: stateRef.current.sessionId, nextRequestId: requestId });
  }, [abortRequest]);

  const insert = useCallback(() => {
    const current = stateRef.current;
    if (current.phase !== "reviewing") return;
    const target = targetsRef.current.get(current.targetId);
    const plan = insertionFor(current, target, studioRef.current, replaceSelection);
    if (plan.blocked || !plan.fits) return;
    // Only the field's value changes. Nothing is submitted, and Enter is never simulated.
    target.current.setValue(plan.nextValue);
    focusAfterCloseRef.current = { element: target.current.getElement(), caret: plan.caret };
    dispatch({ type: "INSERTED", sessionId: current.sessionId });
    setAnnouncement(`Transcript inserted into ${target.current.label}. Nothing was sent.`);
  }, [replaceSelection]);

  // The visible timer. Elapsed time comes from the session's clock, so a delayed tick is never wrong.
  const { phase: currentPhase, sessionId: currentSessionId } = state;
  useEffect(() => {
    if (currentPhase !== "recording") return undefined;
    const timer = setInterval(() => {
      const session = sessionRef.current;
      if (session) dispatch({ type: "TICK", sessionId: currentSessionId, elapsedMs: session.elapsedMs() });
    }, 250);
    return () => clearInterval(timer);
  }, [currentPhase, currentSessionId]);

  // Lifecycle guards. Each one only stops or cancels; none uploads or inserts.
  const guard = useCallback((reason, matches = () => true) => {
    const current = stateRef.current;
    if (!current.open || !matches(current)) return;
    if (current.phase === "requesting_permission") cancel();
    else if (current.phase === "recording") stopRecording(reason);
  }, [cancel, stopRecording]);

  useEffect(() => {
    guard("studio", (current) => targetsRef.current.get(current.targetId)?.current?.studio !== activeStudio);
  }, [activeStudio, guard]);

  useEffect(() => {
    const onVisibility = () => {
      if (document.visibilityState === "hidden") guard("hidden");
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, [guard]);

  useEffect(() => () => {
    sessionRef.current?.cancel();
    abortRef.current?.abort();
  }, []);

  const register = useCallback((targetId, ref) => {
    targetsRef.current.set(targetId, ref);
    return () => {
      if (targetsRef.current.get(targetId) !== ref) return;
      targetsRef.current.delete(targetId);
      const current = stateRef.current;
      // The field is gone: never keep the microphone running for it.
      if (current.open && current.targetId === targetId && ["requesting_permission", "recording"].includes(current.phase)) {
        cancel();
      }
    };
  }, [cancel]);

  const notifyDisabled = useCallback((targetId) => {
    guard("disabled", (current) => current.targetId === targetId);
  }, [guard]);

  const notifyChanged = useCallback((targetId) => {
    const current = stateRef.current;
    if (current.open && current.targetId === targetId) setTargetRevision((n) => n + 1);
  }, []);

  const cancelTargets = useCallback((targetIds) => {
    const current = stateRef.current;
    if (current.open && targetIds.includes(current.targetId)) cancel();
  }, [cancel]);

  const handleCloseFocus = useCallback((event) => {
    event.preventDefault();
    const pending = focusAfterCloseRef.current;
    focusAfterCloseRef.current = null;
    const targetId = lastTargetRef.current;
    setTimeout(() => {
      if (pending?.element?.isConnected) {
        pending.element.focus();
        try {
          pending.element.setSelectionRange(pending.caret, pending.caret);
        } catch {
          /* not a text field */
        }
        return;
      }
      targetsRef.current.get(targetId)?.current?.button()?.focus();
    }, 0);
  }, []);

  const target = state.targetId ? targetsRef.current.get(state.targetId) : null;

  const value = useMemo(() => ({
    available: status.available,
    cleanupAvailable: status.cleanupAvailable,
    transcriptionExhausted: exhausted.transcription,
    isOpen: state.open,
    phase: state.phase,
    activeTargetId: state.open ? state.targetId : null,
    open,
    register,
    notifyDisabled,
    notifyChanged,
    cancelTargets,
  }), [status, exhausted.transcription, state.open, state.phase, state.targetId, open, register, notifyDisabled, notifyChanged, cancelTargets]);

  return (
    <DictationContext.Provider value={value}>
      {children}
      {/* An open session stays on screen whatever the status says, so a transcript under review
          is never discarded because a provider or allowance became unavailable. */}
      {(status.available || state.open) && (
        <DictationDialog
          state={state}
          target={target?.current}
          insertion={state.phase === "reviewing" || state.phase === "cleaning"
            ? insertionFor(state, target, activeStudio, replaceSelection)
            : null}
          status={status}
          limits={limits}
          language={language}
          onLanguage={setLanguage}
          acknowledged={acknowledged}
          replaceSelection={replaceSelection}
          onReplaceSelection={setReplaceSelection}
          correctionsChecked={correctionsChecked}
          onCorrectionsChecked={setCorrectionsChecked}
          cleanupExhausted={exhausted.cleanup}
          onStart={() => startRecording(state.sessionId)}
          onStop={() => stopRecording("user")}
          onTranscribe={transcribeRecording}
          onCleanUp={cleanUp}
          onStopCleanup={stopCleanup}
          onEdit={(text) => dispatch({ type: "EDIT", sessionId: state.sessionId, text })}
          onChoose={(choice) => {
            setCorrectionsChecked(null);
            dispatch({ type: "CHOOSE", sessionId: state.sessionId, choice });
          }}
          onDecide={(id, status, confirmed = false) => {
            // The text changes, so an earlier "I have checked" no longer covers it.
            setCorrectionsChecked(null);
            // `confirmed` is the second, explicit confirmation of a high-impact correction (SuggestedCorrections).
            dispatch({ type: "DECIDE", sessionId: state.sessionId, id, status, confirmed: confirmed === true });
            setAnnouncement({ accepted: "Correction accepted.", rejected: "Correction rejected.", pending: "Decision undone." }[status]);
          }}
          onInsert={insert}
          onCancel={cancel}
          onCloseAutoFocus={handleCloseFocus}
        />
      )}
      <p className="dictation-sr-only" role="status" aria-live="polite" data-testid="dictation-announcer">
        {announcement}
      </p>
    </DictationContext.Provider>
  );
}
