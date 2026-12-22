import { useEffect, useRef, useState } from "react";
import axios from "axios";
import { toast } from "sonner";
import {
  AlertTriangle, ArrowRight, Check, Copy, CornerDownLeft, FlaskConical, Loader2, MessageSquareReply,
  Pencil, RotateCcw, ShieldCheck, Sparkles, Undo2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import CharCount, { warnIfPasteTooLong } from "@/components/CharCount";
import HowItWorks, { CONVERSATION_GUIDE } from "@/components/HowItWorks";
import DictationControl from "@/components/dictation/DictationControl";
import { useDictation } from "@/components/dictation/DictationProvider";
import { splitNotes } from "@/lib/conversation/notes";
import "@/components/ConversationStudio.css";

// Empty in production so requests go to the same origin (/api on Vercel).
const BACKEND_URL = process.env.REACT_APP_BACKEND_URL || "";
const TURN_URL = `${BACKEND_URL}/api/conversation/turn`;

// Limits enforced by the backend (backend/conversation_studio.py).
const LIMITS = {
  received: 8000, intent: 2000, instruction: 1000, historyTurns: 10, earlierInstructions: 40, earlierChars: 12000,
};

// A fictional scenario for demonstrations. No real people or organisations.
const EXAMPLE = {
  received:
    "We are concerned about the slow fieldwork progress. Please confirm whether you can complete the " +
    "remaining 150 interviews by Friday.",
  intent:
    "We completed 70 interviews today, but the incidence rate is low. I don't want to commit to Friday. " +
    "Request an extension until Monday without sounding defensive.",
};

const DEFAULT_SUGGESTIONS = ["Make it shorter", "Make it more diplomatic"];

function errorMessage(err) {
  // Only show server messages that are plain text (not HTML error pages or objects).
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string" && detail) return detail;
  if (err?.response?.status === 429) return "Too many requests. Please wait a minute and try again.";
  if (!err?.response) return "Could not reach WriteWise. Check your connection and try again.";
  return "Something went wrong. Please try again.";
}

function copyText(text) {
  if (navigator.clipboard?.writeText) {
    return navigator.clipboard.writeText(text).catch(() => legacyCopy(text));
  }
  return Promise.resolve(legacyCopy(text));
}

function legacyCopy(text) {
  const el = document.createElement("textarea");
  el.value = text;
  el.setAttribute("readonly", "");
  el.style.position = "fixed";
  el.style.opacity = "0";
  document.body.appendChild(el);
  el.select();
  document.execCommand("copy");
  document.body.removeChild(el);
}

function warnAboutSecrets(count) {
  if (!count) return;
  toast.warning(`Removed ${count} possible secret${count === 1 ? "" : "s"} before processing`, {
    description: "Text that looked like an API key, password or token was replaced before it was sent to the AI.",
  });
}

function Section({ title, icon: Icon, children, className = "", testId, action }) {
  return (
    <section className={`cs-card ${className}`} data-testid={testId}>
      <div className="cs-card-head">
        <h3 className="cs-card-title">
          {Icon && <Icon size={14} strokeWidth={1.75} aria-hidden="true" />}
          {title}
        </h3>
        {action}
      </div>
      {children}
    </section>
  );
}

function BulletGroup({ label, items, empty, hint, testId }) {
  if (!items?.length && !empty) return null;
  return (
    <div className="cs-group" data-testid={testId}>
      <h4 className="cs-group-label">{label}</h4>
      {hint && <p className="cs-hint cs-group-hint">{hint}</p>}
      {items?.length ? (
        <ul className="cs-list">
          {items.map((item) => <li key={item}>{item}</li>)}
        </ul>
      ) : (
        <p className="cs-empty">{empty}</p>
      )}
    </div>
  );
}

// Instructions that no longer fit in the history sent to the AI. The server reads them only to check what
// you agreed to or withdrew. The newest are kept; the server is told if older ones had to be left out.
function earlierInstructions(turns) {
  const older = turns.slice(0, -LIMITS.historyTurns);
  const kept = [];
  let chars = 0;
  for (const { instruction, suggested } of [...older].reverse()) {
    chars += instruction.length;
    if (kept.length === LIMITS.earlierInstructions || chars > LIMITS.earlierChars) break;
    kept.unshift({ instruction, ...fromSuggestion(suggested) });
  }
  return { earlier_instructions: kept, earlier_instructions_omitted: kept.length < older.length };
}

const lettersOf = (text) => text.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");

const fromSuggestion = (suggested) => (suggested ? { suggested_text: suggested } : {});

// The server says what each constraint is about (constraint_kinds, same order). Anything without a kind
// is listed as a plain constraint.
function groupConstraints(constraints = [], kinds = []) {
  const groups = { limits: [], commitments: [], style: [] };
  constraints.forEach((text, index) => {
    const kind = kinds[index];
    if (kind === "commitment") groups.commitments.push(text);
    else if (["tone", "length", "format"].includes(kind)) groups.style.push(text);
    else groups.limits.push(text);
  });
  return groups;
}

const aiNotesOf = (session) =>
  session?.warnings.filter((warning) => warning.source !== "check").map((warning) => warning.message) ?? [];

const CHANGE_LABELS = { added: "Added", updated: "Updated", removed: "Removed" };

function LedgerChanges({ changes }) {
  if (!changes?.length) return null;
  return (
    <div className="cs-changes" data-testid="cs-ledger-changes">
      <h4 className="cs-group-label">Changed in the last turn</h4>
      <ul className="cs-list cs-change-list">
        {changes.map((change, index) => (
          <li key={`${change.action}-${change.before}-${change.after}-${index}`} className={`cs-change cs-change-${change.action}`}>
            <span className="cs-change-tag">{CHANGE_LABELS[change.action]} {change.kind}</span>
            {change.action === "updated" ? (
              <span><s>{change.before}</s> <ArrowRight size={11} aria-label="changed to" /> {change.after}</span>
            ) : (
              <span>{change.action === "removed" ? <s>{change.before}</s> : change.after}</span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Conversation Studio: paste a received message, say what you want, get a reply and refine it
 * by talking. The whole session lives in this component's memory; nothing is stored. The
 * component stays mounted while Writing Studio is shown, so switching studios keeps the session.
 */
export default function ConversationStudio({ onBusyChange }) {
  const [received, setReceived] = useState("");
  const [intent, setIntent] = useState("");
  const [instruction, setInstruction] = useState("");
  // null until a reply exists. Holds everything sent back to the server on each refinement.
  const [session, setSession] = useState(null);
  // Earlier sessions, so the last refinement can be undone.
  const [versions, setVersions] = useState([]);
  const [busy, setBusy] = useState(null); // "initial" | "refine" | null
  const [error, setError] = useState(null);
  const [question, setQuestion] = useState(null); // a clarifying question when no reply was drafted
  const [copied, setCopied] = useState(false);

  // Guards against double submission and against a late response landing after a reset.
  const busyRef = useRef(false);
  const requestIdRef = useRef(0);
  const resultRef = useRef(null);
  const receivedRef = useRef(null);
  const instructionRef = useRef(null);
  // The AI suggestion the text in the box started from, or null. Choosing or editing one is not the same as
  // saying it, so the server is told: it can change style, but cannot commit the user to anything. The mark
  // stays through every edit and goes only when the box is emptied or the instruction has been applied.
  const [suggestedFrom, setSuggestedFrom] = useState(null);
  const pickedRef = useRef([]); // every suggestion picked in this conversation
  const { cancelTargets: cancelDictation } = useDictation();

  useEffect(() => {
    onBusyChange?.(Boolean(busy));
  }, [busy, onBusyChange]);

  // Typing and dictation both come through here.
  const handleInstructionChange = (value) => {
    setInstruction(value);
    if (!value.trim()) {
      setSuggestedFrom(null);
      return;
    }
    // Pasting a picked suggestion back, or undoing the deletion (Ctrl+Z), brings the mark back too.
    const restored = pickedRef.current.find((picked) => lettersOf(value).includes(lettersOf(picked)));
    if (restored) setSuggestedFrom((current) => current ?? restored);
  };

  const startRequest = (kind) => {
    busyRef.current = true;
    setBusy(kind);
    setError(null);
    requestIdRef.current += 1;
    return requestIdRef.current;
  };

  const endRequest = (id) => {
    if (id !== requestIdRef.current) return;
    busyRef.current = false;
    setBusy(null);
  };

  const handleGenerate = async () => {
    if (busyRef.current) return;
    if (!received.trim()) {
      toast.error("Paste the message you received first.");
      receivedRef.current?.focus();
      return;
    }
    if (!intent.trim()) {
      toast.error("Say what you want your reply to do.");
      document.getElementById("cs-intent")?.focus();
      return;
    }
    const id = startRequest("initial");
    setQuestion(null);
    try {
      const { data } = await axios.post(TURN_URL, { received_message: received.trim(), intent: intent.trim() });
      if (id !== requestIdRef.current) return;
      warnAboutSecrets(data.secrets_redacted);
      if (!data.reply) {
        // The AI needs one detail before it can draft. Inputs stay as they are.
        setQuestion(data.clarifying_question || "Please add more detail about what you want to say.");
        return;
      }
      setVersions([]);
      setSession({
        received: received.trim(),
        intent: intent.trim(),
        understanding: data.understanding,
        reply: data.reply,
        commentary: data.commentary,
        question: data.clarifying_question,
        facts: data.facts,
        constraints: data.constraints,
        constraintKinds: data.constraint_kinds,
        changes: [],
        warnings: data.warnings,
        suggestions: data.suggestions,
        turns: [],
        mock: data.mock,
      });
      setInstruction("");
      setTimeout(() => resultRef.current?.focus({ preventScroll: false }), 60);
    } catch (err) {
      if (id !== requestIdRef.current) return;
      const message = errorMessage(err);
      setError({ message, action: "initial" });
      toast.error(message);
    } finally {
      endRequest(id);
    }
  };

  const handleRefine = async (text) => {
    const wanted = (text ?? instruction).trim();
    if (busyRef.current || !session) return;
    if (!wanted) {
      toast.error("Describe the change you want.");
      instructionRef.current?.focus();
      return;
    }
    const current = session;
    const suggested = suggestedFrom;
    const id = startRequest("refine");
    // Keep the instruction in the box until it has been applied, so a failed request loses nothing.
    setInstruction(wanted);
    try {
      const { data } = await axios.post(TURN_URL, {
        received_message: current.received,
        intent: current.intent,
        facts: current.facts,
        constraints: current.constraints,
        current_draft: current.reply,
        history: current.turns.slice(-LIMITS.historyTurns)
          .map(({ instruction: i, reply, suggested: s }) => ({ instruction: i, reply, ...fromSuggestion(s) })),
        ...earlierInstructions(current.turns),
        instruction: wanted,
        ...fromSuggestion(suggested),
      });
      if (id !== requestIdRef.current) return;
      warnAboutSecrets(data.secrets_redacted);
      const reply = data.reply || current.reply;
      setVersions((prev) => [...prev, current]);
      setSession({
        ...current,
        reply,
        commentary: data.commentary,
        question: data.clarifying_question,
        facts: data.facts,
        constraints: data.constraints,
        constraintKinds: data.constraint_kinds,
        changes: data.ledger_changes,
        warnings: data.warnings,
        // AI notes an earlier version already showed. Kept with the session, so undo restores them too.
        seenNotes: [...(current.seenNotes ?? []), ...aiNotesOf(current)],
        suggestions: data.suggestions,
        turns: [...current.turns, { instruction: wanted, reply, suggested }],
        mock: data.mock,
      });
      setInstruction("");
      setSuggestedFrom(null);
      setCopied(false);
    } catch (err) {
      if (id !== requestIdRef.current) return;
      const message = errorMessage(err);
      setError({ message, action: "refine" });
      toast.error(message);
    } finally {
      endRequest(id);
    }
  };

  const handleUndo = () => {
    if (busyRef.current || !versions.length) return;
    setSession(versions[versions.length - 1]);
    setVersions((prev) => prev.slice(0, -1));
    setError(null);
    setCopied(false);
    toast("Last change undone");
  };

  const clearAll = () => {
    requestIdRef.current += 1; // a response still in flight is ignored
    cancelDictation(["cs-intent", "cs-instruction"]);
    busyRef.current = false;
    setBusy(null);
    setSession(null);
    setVersions([]);
    setReceived("");
    setIntent("");
    setInstruction("");
    setSuggestedFrom(null);
    pickedRef.current = [];
    setError(null);
    setQuestion(null);
    setCopied(false);
  };

  const handleReset = () => {
    const snapshot = { received, intent, instruction, session, versions, suggestedFrom, picked: pickedRef.current };
    clearAll();
    if (snapshot.session || snapshot.received.trim() || snapshot.intent.trim()) {
      toast("Conversation cleared", {
        duration: 8000, // long enough to notice and undo an accidental reset
        action: {
          label: "Undo",
          onClick: () => {
            setReceived(snapshot.received);
            setIntent(snapshot.intent);
            setInstruction(snapshot.instruction);
            setSuggestedFrom(snapshot.suggestedFrom);
            pickedRef.current = snapshot.picked;
            setSession(snapshot.session);
            setVersions(snapshot.versions);
          },
        },
      });
    }
    setTimeout(() => receivedRef.current?.focus(), 60);
  };

  // Back to the two inputs with their text intact, to change them and generate again.
  const handleEditInputs = () => {
    if (busyRef.current) return;
    setSession(null);
    setVersions([]);
    setError(null);
    setTimeout(() => receivedRef.current?.focus(), 60);
  };

  const handleLoadExample = () => {
    if (busyRef.current) return;
    setReceived(EXAMPLE.received);
    setIntent(EXAMPLE.intent);
    setQuestion(null);
    setError(null);
  };

  const handleCopy = () => {
    copyText(session.reply).then(() => {
      toast.success("Reply copied to clipboard");
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  const handleInstructionKey = (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      handleRefine();
    }
  };

  // A suggestion only fills the box. The user reads it and applies it, so nothing the AI proposed
  // becomes "what the user asked for" without the user choosing it.
  const handleSuggestion = (suggestion) => {
    setInstruction(suggestion);
    setSuggestedFrom(suggestion.trim());
    pickedRef.current = [...new Set([...pickedRef.current, suggestion.trim()])];
    instructionRef.current?.focus();
  };

  const understanding = session?.understanding;
  const checkWarnings = session?.warnings.filter((warning) => warning.source === "check") ?? [];
  const aiNotes = splitNotes(aiNotesOf(session), session?.seenNotes);
  // Who said a fact and whether it may be used are two things. One the user may have taken back keeps its source and
  // comes with status "unconfirmed": it is shown apart, and goes back to the server exactly as the server sent it.
  const waiting = (fact) => fact.status === "unconfirmed" && ["user", "sender"].includes(fact.source);
  const userFacts = session?.facts.filter((fact) => fact.source === "user" && !waiting(fact)).map((fact) => fact.text) ?? [];
  const senderFacts = session?.facts.filter((fact) => fact.source === "sender" && !waiting(fact)).map((fact) => fact.text) ?? [];
  const waitingFacts = session?.facts.filter(waiting).map((fact) => fact.text) ?? [];
  // Neither of them said it, as far as the server can tell. Never shown as a fact of either.
  const assumedFacts = session?.facts.filter((fact) => !["user", "sender"].includes(fact.source)).map((fact) => fact.text) ?? [];
  const constraintGroups = groupConstraints(session?.constraints, session?.constraintKinds);
  const suggestions = session
    ? [...new Set([...(session.suggestions || []), ...DEFAULT_SUGGESTIONS])]
        .filter((s) => !session.turns.some((turn) => turn.instruction.toLowerCase() === s.toLowerCase()))
        .slice(0, 4)
    : [];

  return (
    <main className={`cs-root${session ? " has-session" : ""}`} aria-labelledby="cs-title" data-testid="conversation-studio">
      <div className="cs-hero">
        <div>
          <h1 className="heading-1" id="cs-title">
            Understand the message. <span className="heading-accent">Reply on your terms.</span>
          </h1>
          <p className="subheading">
            Paste a message you received and say what you want. WriteWise works out what the sender is
            asking, drafts your reply, and keeps your facts and limits intact while you refine it.
          </p>
        </div>
        {/* Always present (disabled when there is nothing to clear) so the layout never jumps. */}
        <button
          type="button"
          className="cs-ghost-btn"
          onClick={handleReset}
          disabled={!session && !received && !intent}
          data-testid="cs-reset-btn"
        >
          <RotateCcw size={13} strokeWidth={1.75} aria-hidden="true" />
          New conversation
        </button>
      </div>

      {!session && (
        <form
          className="cs-compose"
          onSubmit={(e) => { e.preventDefault(); handleGenerate(); }}
          aria-busy={busy === "initial"}
          data-testid="cs-compose"
        >
          <div className="cs-inputs">
            <div className="editor-card cs-field">
              <div className="field-label-row">
                <label className="input-label" htmlFor="cs-received">Message you received</label>
                <CharCount id="cs-received-count" value={received} max={LIMITS.received} />
              </div>
              <textarea
                id="cs-received"
                ref={receivedRef}
                data-testid="cs-received-input"
                className="cs-textarea cs-textarea-tall"
                value={received}
                onChange={(e) => setReceived(e.target.value)}
                onPaste={(e) => warnIfPasteTooLong(e, LIMITS.received, "Message you received")}
                maxLength={LIMITS.received}
                aria-describedby="cs-received-count"
                placeholder="Paste the email or message you need to answer..."
                disabled={Boolean(busy)}
              />
            </div>

            <div className="editor-card cs-field">
              <div className="field-label-row">
                <label className="input-label" htmlFor="cs-intent">What you want to say</label>
                <div className="editor-meta">
                  <DictationControl
                    targetId="cs-intent"
                    inputId="cs-intent"
                    label="What you want to say"
                    studio="conversation"
                    value={intent}
                    onChange={setIntent}
                    maxLength={LIMITS.intent}
                    disabled={Boolean(busy)}
                    commitmentSensitive
                  />
                  <CharCount id="cs-intent-count" value={intent} max={LIMITS.intent} />
                </div>
              </div>
              <textarea
                id="cs-intent"
                data-testid="cs-intent-input"
                className="cs-textarea cs-textarea-tall"
                value={intent}
                onChange={(e) => setIntent(e.target.value)}
                onPaste={(e) => warnIfPasteTooLong(e, LIMITS.intent, "What you want to say")}
                maxLength={LIMITS.intent}
                aria-describedby="cs-intent-count cs-intent-hint"
                placeholder="In your own words: the facts, what you can and cannot commit to, and the tone you want..."
                disabled={Boolean(busy)}
              />
              <p className="cs-hint" id="cs-intent-hint">
                Rough notes are fine. Anything you do not say here will not be promised on your behalf.
              </p>
            </div>
          </div>

          {question && (
            <div className="cs-notice cs-notice-question" role="status" data-testid="cs-question">
              <strong>One thing is needed before drafting:</strong> {question} Add it to "What you want to say"
              and generate again.
            </div>
          )}

          {error?.action === "initial" && (
            <div className="cs-notice cs-notice-error" role="alert" data-testid="cs-error">
              <AlertTriangle size={15} strokeWidth={1.75} aria-hidden="true" />
              <span>{error.message} Your text is still here.</span>
            </div>
          )}

          <div className="controls-row cs-actions">
            <Button
              type="submit"
              data-testid="cs-generate-btn"
              disabled={Boolean(busy)}
              aria-busy={busy === "initial"}
              className={`generate-btn${busy === "initial" ? " is-loading" : ""}`}
            >
              <span className="generate-sheen" aria-hidden="true" />
              {busy === "initial" ? (
                <>
                  <Loader2 size={16} className="spin" strokeWidth={1.75} aria-hidden="true" />
                  Reading and drafting...
                </>
              ) : (
                <>
                  <Sparkles size={16} strokeWidth={1.75} className="generate-icon" aria-hidden="true" />
                  {error?.action === "initial" ? "Try again" : "Generate response"}
                  <ArrowRight size={15} strokeWidth={1.75} className="generate-arrow" aria-hidden="true" />
                </>
              )}
            </Button>
            <button
              type="button"
              className="cs-ghost-btn"
              onClick={handleLoadExample}
              disabled={Boolean(busy)}
              data-testid="cs-example-btn"
            >
              <FlaskConical size={13} strokeWidth={1.75} aria-hidden="true" />
              Load example
            </button>
          </div>

          {busy === "initial" && (
            <p className="cs-status" role="status" aria-live="polite" data-testid="cs-loading">
              Working out what the sender is asking and drafting your reply. This can take a little while.
            </p>
          )}

          <p className="cs-privacy" data-testid="cs-privacy">
            <ShieldCheck size={14} strokeWidth={1.75} aria-hidden="true" />
            <span>
              WriteWise does not save this conversation: it lives only in this tab and is gone when you reset or
              reload. Your text is sent to OpenAI, an external AI service, to draft the reply, so leave out passwords
              and anything confidential. Always read the reply before you send it.
            </span>
          </p>

          <HowItWorks {...CONVERSATION_GUIDE} />
        </form>
      )}

      {session && (
        <div className="cs-workspace" data-testid="cs-workspace">
          <div className="cs-main">
            <Section
              title="Suggested response"
              icon={MessageSquareReply}
              className={`cs-reply-card${busy === "refine" ? " is-updating" : ""}`}
              testId="cs-reply-card"
              action={
                <div className="cs-reply-actions">
                  {session.mock && (
                    <span className="cs-badge" data-testid="cs-mock-badge" title="The server is in demo mode. No AI service was called.">
                      Demo data
                    </span>
                  )}
                  <Button
                    variant="outline"
                    size="sm"
                    className="copy-btn"
                    onClick={handleCopy}
                    data-testid="cs-copy-btn"
                    aria-label={copied ? "Reply copied" : "Copy reply"}
                  >
                    {copied ? <><Check size={13} strokeWidth={1.5} />Copied</> : <><Copy size={13} strokeWidth={1.5} />Copy reply</>}
                  </Button>
                </div>
              }
            >
              <div className="cs-reply" ref={resultRef} tabIndex={-1} aria-live="polite" aria-busy={busy === "refine"}>
                <pre className="cs-reply-text" data-testid="cs-reply-text">{session.reply}</pre>
              </div>
              {busy === "refine" && (
                <p className="cs-status cs-status-inline" role="status" data-testid="cs-refining">
                  <Loader2 size={14} className="spin" strokeWidth={1.75} aria-hidden="true" />
                  Applying your change...
                </p>
              )}
              {session.commentary && (
                <p className="cs-commentary" data-testid="cs-commentary">
                  <span className="cs-commentary-label">{session.turns.length ? "What changed" : "About this draft"}</span> {session.commentary}
                </p>
              )}
              {session.question && (
                <p className="cs-notice cs-notice-question" data-testid="cs-inline-question">
                  <strong>A question for you:</strong> {session.question}
                </p>
              )}
            </Section>

            <Section
              title="Check before sending"
              icon={AlertTriangle}
              className={`cs-warnings${checkWarnings.length ? " has-warnings" : ""}`}
              testId="cs-warnings"
            >
              {checkWarnings.length ? (
                <ul className="cs-warning-list" data-testid="cs-check-warnings">
                  {checkWarnings.map((warning) => (
                    <li key={warning.message} className="cs-warning cs-warning-check">
                      <span className="cs-warning-tag">Automatic check</span>
                      <span>{warning.message}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="cs-empty">
                  No commitment check was triggered. The checks are not exhaustive, so read the reply before you
                  send it.
                </p>
              )}
              {(aiNotes.fresh.length > 0 || aiNotes.repeated.length > 0) && (
                <div className="cs-notes" data-testid="cs-ai-notes">
                  <BulletGroup label="Notes from the AI" items={aiNotes.fresh} />
                  <BulletGroup label="Still applies, from an earlier version" items={aiNotes.repeated} testId="cs-repeated-notes" />
                </div>
              )}
            </Section>

            <Section title="Refine by talking" icon={Pencil} testId="cs-refine">
              <form onSubmit={(e) => { e.preventDefault(); handleRefine(); }} className="cs-refine-form">
                <label className="cs-sr-only" htmlFor="cs-instruction">Describe the change you want</label>
                <div className="cs-refine-row">
                  <textarea
                    id="cs-instruction"
                    ref={instructionRef}
                    data-testid="cs-instruction-input"
                    className="cs-textarea cs-textarea-instruction"
                    rows={2}
                    value={instruction}
                    onChange={(e) => handleInstructionChange(e.target.value)}
                    onKeyDown={handleInstructionKey}
                    maxLength={LIMITS.instruction}
                    placeholder='Tell me what to change, e.g. "Do not mention the incidence rate"'
                    disabled={Boolean(busy)}
                    aria-describedby="cs-instruction-hint"
                  />
                  {/* Dictation only fills the box. It never presses Enter or applies the change. */}
                  <DictationControl
                    targetId="cs-instruction"
                    inputId="cs-instruction"
                    label="Refinement instruction"
                    studio="conversation"
                    value={instruction}
                    onChange={handleInstructionChange}
                    maxLength={LIMITS.instruction}
                    disabled={Boolean(busy)}
                    commitmentSensitive
                    className="dictation-trigger-tall"
                  />
                  <Button
                    type="submit"
                    className="cs-apply-btn"
                    disabled={Boolean(busy)}
                    aria-busy={busy === "refine"}
                    data-testid="cs-refine-btn"
                  >
                    {busy === "refine" ? (
                      <Loader2 size={15} className="spin" strokeWidth={1.75} aria-hidden="true" />
                    ) : (
                      <CornerDownLeft size={15} strokeWidth={1.75} aria-hidden="true" />
                    )}
                    {error?.action === "refine" ? "Try again" : "Apply"}
                  </Button>
                </div>
                <p className="cs-hint" id="cs-instruction-hint">
                  Enter applies the change, Shift+Enter adds a line. Your facts and constraints stay in force
                  unless you change them.
                </p>
                {suggestedFrom && instruction.trim() !== suggestedFrom && (
                  <p className="cs-hint" role="status" data-testid="cs-suggestion-hint">
                    This started from an AI suggestion. It can change the style, but it does not commit you to
                    anything or lift a limit. To do that, clear the box and write it yourself.
                  </p>
                )}
              </form>

              {error?.action === "refine" && (
                <div className="cs-notice cs-notice-error" role="alert" data-testid="cs-error">
                  <AlertTriangle size={15} strokeWidth={1.75} aria-hidden="true" />
                  <span>{error.message} Your reply and your instruction are unchanged.</span>
                </div>
              )}

              {suggestions.length > 0 && (
                <div className="cs-chips" role="group" aria-label="Suggested changes. Choosing one fills the box above.">
                  {suggestions.map((suggestion) => (
                    <button
                      key={suggestion}
                      type="button"
                      className="cs-chip"
                      onClick={() => handleSuggestion(suggestion)}
                      disabled={Boolean(busy)}
                    >
                      {suggestion}
                    </button>
                  ))}
                </div>
              )}

              {session.turns.length > 0 && (
                <div className="cs-history" data-testid="cs-history">
                  <div className="cs-history-head">
                    <h4 className="cs-group-label">Changes so far</h4>
                    <button
                      type="button"
                      className="cs-ghost-btn cs-ghost-small"
                      onClick={handleUndo}
                      disabled={Boolean(busy)}
                      data-testid="cs-undo-btn"
                    >
                      <Undo2 size={12} strokeWidth={1.75} aria-hidden="true" />
                      Undo last change
                    </button>
                  </div>
                  <ol className="cs-history-list">
                    {session.turns.map((turn, index) => (
                      <li key={`${index}-${turn.instruction}`}>{turn.instruction}</li>
                    ))}
                  </ol>
                </div>
              )}
            </Section>
          </div>

          <aside className="cs-side" aria-label="Message understanding and context">
            {understanding && (
              <Section title="Message understanding" testId="cs-understanding">
                {understanding.summary && <p className="cs-summary">{understanding.summary}</p>}
                <BulletGroup label="Sender's concerns" items={understanding.sender_concerns} />
                <BulletGroup label="What they ask for" items={understanding.requested_actions} />
                <BulletGroup label="Deadlines" items={understanding.deadlines} empty="None stated." />
                <BulletGroup label="Unclear or assumed" items={understanding.uncertainties} />
              </Section>
            )}

            <Section title="Context ledger" testId="cs-ledger">
              <p className="cs-hint cs-ledger-intro">
                What every version of the reply is held to. It changes only when you say so.
              </p>
              <BulletGroup label="Facts from you" items={userFacts} empty="None yet." />
              <BulletGroup label="Your constraints" items={constraintGroups.limits} empty="None yet." />
              <BulletGroup label="Commitments you made" items={constraintGroups.commitments} />
              <BulletGroup label="Style and length" items={constraintGroups.style} />
              <BulletGroup label="Stated by the sender" items={senderFacts} />
              <BulletGroup
                label="Needs your word"
                items={waitingFacts}
                hint="This may have been taken back. It is kept but not used until you say whether it is wrong, or say it again."
                testId="cs-waiting"
              />
              <BulletGroup
                label="Unconfirmed"
                items={assumedFacts}
                hint="Noted by the AI, but not found in your words or the message. If one is right, say so in your own words."
                testId="cs-unconfirmed"
              />
              <LedgerChanges changes={session.changes} />
            </Section>

            <details className="cs-card cs-original" data-testid="cs-original">
              <summary className="cs-card-title">Original message and your intention</summary>
              <h4 className="cs-group-label">Message you received</h4>
              <p className="cs-original-text">{session.received}</p>
              <h4 className="cs-group-label">What you wanted to say</h4>
              <p className="cs-original-text">{session.intent}</p>
              <button
                type="button"
                className="cs-ghost-btn cs-ghost-small"
                onClick={handleEditInputs}
                disabled={Boolean(busy)}
                data-testid="cs-edit-inputs-btn"
              >
                <Pencil size={12} strokeWidth={1.75} aria-hidden="true" />
                Edit these and start over
              </button>
            </details>

            <p className="cs-privacy cs-privacy-compact">
              <ShieldCheck size={14} strokeWidth={1.75} aria-hidden="true" />
              <span>Not saved by WriteWise. You are the one who sends the reply, so check it first.</span>
            </p>
          </aside>
        </div>
      )}
    </main>
  );
}
