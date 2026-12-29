import { useEffect, useRef } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { AlertTriangle, Loader2, Mic, RotateCcw, ShieldCheck, Square, X } from "lucide-react";
import TranscriptReview from "@/components/dictation/TranscriptReview";

export const LANGUAGE_OPTIONS = [
  ["auto", "Detect automatically"],
  ["en", "English"],
  ["hi", "Hindi"],
  ["hi-en", "Hindi and English mixed (experimental)"],
];

const STOP_REASONS = {
  "time-limit": (limit) => `Recording stopped at the ${limit} limit. Everything up to that point is kept.`,
  "size-limit": () => "Recording stopped because it reached the size limit. Everything up to that point is kept.",
  studio: () => "Recording stopped because you switched studio. Your recording is kept.",
  hidden: () => "Recording stopped because the page was hidden. Your recording is kept.",
  disabled: () => "Recording stopped because the field became busy. Your recording is kept.",
  interrupted: () => "The microphone stopped unexpectedly (it may have been disconnected). Your recording so far is kept.",
};

export const formatTime = (ms) => {
  const seconds = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
};

function LanguageSelect({ value, onChange, disabled }) {
  return (
    <div className="dictation-field">
      <label className="dictation-label" htmlFor="dictation-language">Spoken language</label>
      <select
        id="dictation-language"
        className="dictation-select"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        disabled={disabled}
        data-testid="dictation-language"
      >
        {LANGUAGE_OPTIONS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
      </select>
      <p className="dictation-hint">
        Speech is transcribed in the language spoken, never translated. Hindi and mixed Hindi-English results
        have not been evaluated yet, so check them carefully.
      </p>
    </div>
  );
}

function PrivacyNotice({ mock }) {
  return (
    <div className="dictation-privacy" data-testid="dictation-privacy">
      <h3 className="dictation-privacy-title">
        <ShieldCheck size={15} strokeWidth={1.75} aria-hidden="true" />
        Before you dictate
      </h3>
      {mock && (
        <p className="dictation-privacy-demo" data-testid="dictation-privacy-demo">
          Demo mode: recordings go only to this demo server, which discards them. No speech or AI service is
          called. The points below describe the real service.
        </p>
      )}
      <ul>
        <li>The microphone turns on only when you start recording and is released when you stop or cancel.</li>
        <li>
          When you choose <strong>Transcribe</strong>, the recording is sent to OpenAI's speech-to-text service.
          This is cloud transcription, not on this device.
        </li>
        <li>Optional cleanup sends the transcript text, not the audio, to OpenAI.</li>
        <li>You review, and can edit, the text before anything is inserted.</li>
        <li>
          WriteWise does not intentionally save your recordings or transcripts; they are held in this tab's memory
          while you use them. OpenAI handles what it receives under its own data-use and retention policies and the
          settings of the account WriteWise uses.
        </li>
        <li>
          Text redaction cannot protect audio. Avoid recording passwords, keys or other sensitive information.
        </li>
      </ul>
    </div>
  );
}

function Actions({ children }) {
  return <div className="dictation-actions">{children}</div>;
}

// A key held across a focus change must not start recording or submit audio.
export function preventRepeatedActivation(event) {
  if (event.repeat && (event.key === "Enter" || event.key === " ")) event.preventDefault();
}

export default function DictationDialog(props) {
  const { state, target, status, limits, language, onLanguage, acknowledged, onStart, onStop, onTranscribe, onCancel, onCloseAutoFocus } = props;
  const contentRef = useRef(null);
  const { phase, recording } = state;
  const label = target?.label || "this field";
  const limitText = formatTime(limits.maxMs);

  // Land on a status before submission or retry so a key carried over from the
  // previous step cannot activate a newly available action.
  useEffect(() => {
    if (!state.open) return undefined;
    const timer = setTimeout(() => contentRef.current?.querySelector("[data-autofocus]")?.focus(), 0);
    return () => clearTimeout(timer);
  }, [state.open, phase]);

  const tooLarge = recording && recording.bytes > limits.maxBytes;
  const empty = recording && !recording.bytes;

  let body;
  if (phase === "idle") {
    body = (
      <>
        {!acknowledged && <PrivacyNotice mock={status.mock} />}
        <LanguageSelect value={language} onChange={onLanguage} />
        <Actions>
          <button type="button" className="dictation-btn-primary" onClick={onStart} onKeyDown={preventRepeatedActivation} data-autofocus data-testid="dictation-start">
            <Mic size={15} strokeWidth={1.75} aria-hidden="true" />
            Start recording
          </button>
          <button type="button" className="dictation-btn-secondary" onClick={onCancel} data-testid="dictation-cancel">Cancel</button>
        </Actions>
      </>
    );
  } else if (phase === "requesting_permission") {
    body = (
      <>
        <p className="dictation-status" data-testid="dictation-requesting">
          <Loader2 size={15} className="spin" strokeWidth={1.75} aria-hidden="true" />
          Waiting for microphone permission. Allow access in your browser's prompt.
        </p>
        <Actions>
          <button type="button" className="dictation-btn-secondary" onClick={onCancel} data-autofocus data-testid="dictation-cancel">Cancel</button>
        </Actions>
      </>
    );
  } else if (phase === "recording") {
    const ratio = Math.min(1, state.elapsedMs / limits.maxMs);
    body = (
      <>
        <div className="dictation-recording" data-testid="dictation-recording">
          <span className="dictation-rec-dot" aria-hidden="true" />
          <span className="dictation-rec-label">Recording</span>
          <span className="dictation-timer" data-testid="dictation-timer" aria-label={`${formatTime(state.elapsedMs)} of ${limitText}`}>
            {formatTime(state.elapsedMs)} / {limitText}
          </span>
        </div>
        <div className="dictation-meter" aria-hidden="true"><span style={{ transform: `scaleX(${ratio})` }} /></div>
        <p className="dictation-hint">
          Speak naturally; pauses are fine. Recording stops by itself at {limitText}. Nothing is sent until you choose
          Transcribe.
        </p>
        <Actions>
          <button type="button" className="dictation-btn-primary" onClick={onStop} data-autofocus data-testid="dictation-stop">
            <Square size={13} strokeWidth={2} aria-hidden="true" />
            Stop recording
          </button>
          <button type="button" className="dictation-btn-secondary" onClick={onCancel} data-testid="dictation-cancel">Cancel</button>
        </Actions>
      </>
    );
  } else if (phase === "recorded") {
    const reason = STOP_REASONS[recording?.reason];
    body = (
      <>
        {reason && <p className="dictation-notice" data-testid="dictation-stop-reason">{reason(limitText)}</p>}
        {tooLarge && (
          <p className="dictation-notice dictation-notice-error" role="alert">
            This recording is larger than the {Math.round(limits.maxBytes / 1_000_000)} MB upload limit, so it cannot be
            transcribed. Record a shorter clip.
          </p>
        )}
        {empty && (
          <p className="dictation-notice dictation-notice-error" role="alert">
            No audio was captured. Check your microphone and record again.
          </p>
        )}
        <LanguageSelect value={language} onChange={onLanguage} />
        <Actions>
          <button
            type="button"
            className="dictation-btn-primary"
            onClick={onTranscribe}
            onKeyDown={preventRepeatedActivation}
            disabled={tooLarge || empty}
            data-testid="dictation-transcribe"
          >
            Transcribe
          </button>
          <button type="button" className="dictation-btn-secondary" onClick={onStart} onKeyDown={preventRepeatedActivation} data-testid="dictation-record-again">
            <RotateCcw size={13} strokeWidth={1.75} aria-hidden="true" />
            Record again
          </button>
          <button type="button" className="dictation-btn-secondary" onClick={onCancel} data-testid="dictation-cancel">Discard</button>
        </Actions>
      </>
    );
  } else if (phase === "transcribing") {
    body = (
      <>
        <p className="dictation-status" tabIndex={-1} data-autofocus data-testid="dictation-transcribing">
          <Loader2 size={15} className="spin" strokeWidth={1.75} aria-hidden="true" />
          Transcribing your recording. This usually takes a few seconds.
        </p>
        <p className="dictation-hint">
          Cancelling stops WriteWise waiting for the result. The service may still have processed the audio.
        </p>
        <Actions>
          <button type="button" className="dictation-btn-secondary" onClick={onCancel} data-testid="dictation-cancel">Cancel</button>
        </Actions>
      </>
    );
  } else if (phase === "error") {
    const canTranscribe = Boolean(recording?.bytes) && recording.bytes <= limits.maxBytes && state.error?.retry === "transcribe";
    body = (
      <>
        <div
          className="dictation-notice dictation-notice-error"
          role="alert"
          tabIndex={canTranscribe ? -1 : undefined}
          data-autofocus={canTranscribe || undefined}
          data-testid="dictation-error"
        >
          <AlertTriangle size={15} strokeWidth={1.75} aria-hidden="true" />
          <span>{state.error?.message} Your text in {label} has not changed.</span>
        </div>
        <Actions>
          {canTranscribe && (
            <button type="button" className="dictation-btn-primary" onClick={onTranscribe} onKeyDown={preventRepeatedActivation} data-testid="dictation-retry">
              Transcribe again
            </button>
          )}
          {state.error?.retry && (
            <button
              type="button"
              className={canTranscribe ? "dictation-btn-secondary" : "dictation-btn-primary"}
              onClick={onStart}
              onKeyDown={preventRepeatedActivation}
              data-autofocus={canTranscribe ? undefined : true}
              data-testid="dictation-record-again"
            >
              <RotateCcw size={13} strokeWidth={1.75} aria-hidden="true" />
              Record again
            </button>
          )}
          <button type="button" className="dictation-btn-secondary" onClick={onCancel} data-autofocus={state.error?.retry ? undefined : true} data-testid="dictation-cancel">
            Close
          </button>
        </Actions>
      </>
    );
  } else if (phase === "reviewing" || phase === "cleaning") {
    body = <TranscriptReview {...props} label={label} />;
  }

  return (
    <Dialog.Root open={state.open} onOpenChange={(open) => { if (!open) onCancel(); }}>
      <Dialog.Portal>
        <Dialog.Overlay className="dictation-overlay" />
        <Dialog.Content
          ref={contentRef}
          className="dictation-dialog"
          data-testid="dictation-dialog"
          data-phase={phase}
          onOpenAutoFocus={(event) => event.preventDefault()}
          onCloseAutoFocus={onCloseAutoFocus}
          // A stray click outside must not throw away a recording or an edited transcript.
          onPointerDownOutside={(event) => event.preventDefault()}
          onInteractOutside={(event) => event.preventDefault()}
          // Escape inside a step of its own (the second confirmation of a high-impact correction) closes that step
          // only. The step handles the key itself; here the dialog is kept from closing with it.
          onEscapeKeyDown={(event) => {
            if (event.target instanceof Element && event.target.closest("[data-dictation-inner-step]")) event.preventDefault();
          }}
        >
          <div className="dictation-head">
            <Dialog.Title className="dictation-title">
              <Mic size={16} strokeWidth={1.75} aria-hidden="true" />
              Dictate into {label}
            </Dialog.Title>
            {status.mock && <span className="dictation-badge" title="The server is in demo mode. No speech service is called.">Demo data</span>}
            <Dialog.Close className="dictation-close" aria-label="Cancel dictation" data-testid="dictation-close">
              <X size={16} strokeWidth={1.75} aria-hidden="true" />
            </Dialog.Close>
          </div>
          <Dialog.Description className="dictation-sr-only">
            Record, transcribe and review speech before it is inserted into {label}. Escape cancels without changing
            your text.
          </Dialog.Description>
          <div className={phase === "recorded" ? undefined : "dictation-live"} role="status" aria-live="polite">
            {phase === "recording" && "Recording. Press Stop recording when you finish."}
            {phase === "recorded" && (
              <p className="dictation-status" tabIndex={-1} data-autofocus data-testid="dictation-recorded">
                Recording ready ({formatTime(recording?.durationMs || 0)}). It has not been sent anywhere.
              </p>
            )}
          </div>
          {body}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
