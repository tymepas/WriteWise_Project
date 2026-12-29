import { useEffect, useRef } from "react";
import { Mic } from "lucide-react";
import { useDictation } from "@/components/dictation/DictationProvider";
import { preventRepeatedActivation } from "@/components/dictation/DictationDialog";

/**
 * Microphone button for one text field. Renders nothing unless the server offers Smart Dictation,
 * so the layout is unchanged where it is off. The field's value is only changed through
 * `onChange`, after the user confirms a transcript; nothing is ever submitted.
 */
export default function DictationControl({
  targetId, inputId, label, studio, value, onChange, maxLength, multiline = true, disabled = false,
  commitmentSensitive = false, className = "",
}) {
  const dictation = useDictation();
  const buttonRef = useRef(null);
  const interactedRef = useRef(false);
  const latest = useRef(null);
  latest.current = {
    label,
    studio,
    maxLength,
    multiline,
    disabled,
    commitmentSensitive,
    getValue: () => latest.current.value,
    value,
    setValue: (next) => latest.current.onChange(next),
    onChange,
    getElement: () => document.getElementById(inputId),
    interacted: () => interactedRef.current,
    button: () => buttonRef.current,
  };

  const { register, notifyDisabled, notifyChanged, available } = dictation;
  useEffect(() => register(targetId, latest), [register, targetId]);

  // An open review re-checks the field when it changes (edited, cleared, disabled).
  useEffect(() => {
    notifyChanged(targetId);
  }, [value, disabled, notifyChanged, targetId]);

  // The cursor position is used only if the user has been in the field; otherwise text is appended.
  useEffect(() => {
    const element = document.getElementById(inputId);
    if (!element) return undefined;
    const onFocus = () => { interactedRef.current = true; };
    element.addEventListener("focus", onFocus);
    return () => element.removeEventListener("focus", onFocus);
  }, [inputId, available]);

  useEffect(() => {
    if (disabled) notifyDisabled(targetId);
  }, [disabled, notifyDisabled, targetId]);

  if (!available) return null;

  const mine = dictation.activeTargetId === targetId;
  const recording = mine && dictation.phase === "recording";
  // Kept visible but disabled once the server's transcription limit is spent, so the layout does
  // not change and the reason is available on hover and to screen readers.
  const exhausted = Boolean(dictation.transcriptionExhausted);
  return (
    <button
      ref={buttonRef}
      type="button"
      className={`dictation-trigger${recording ? " is-recording" : ""}${className ? ` ${className}` : ""}`}
      onClick={() => dictation.open(targetId)}
      onKeyDown={preventRepeatedActivation}
      disabled={disabled || exhausted || (dictation.isOpen && !mine)}
      aria-label={exhausted
        ? `Dictate into ${label} (unavailable: the dictation limit for this server session has been reached)`
        : `Dictate into ${label}`}
      aria-haspopup="dialog"
      title={exhausted ? "Dictation limit reached for this server session" : "Dictate: speak instead of typing"}
      data-testid={`dictate-${targetId}`}
    >
      <Mic size={14} strokeWidth={1.75} aria-hidden="true" />
    </button>
  );
}
