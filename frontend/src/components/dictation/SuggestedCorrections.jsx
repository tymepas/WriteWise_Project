import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Check, X } from "lucide-react";
import { undecided } from "@/lib/dictation/corrections";

const CATEGORY_LABELS = {
  number: "Number", date: "Date or time", negation: "Yes or no", commitment: "Promise", condition: "Condition",
  name: "Name", term: "Term", filler: "Filler words", wording: "Wording",
};

const STATUS_LABELS = {
  pending: "Not decided. Your words stay as they are.",
  accepted: "Accepted",
  rejected: "Rejected. Your words stay as they are.",
  stale: "You edited this part, so this can no longer be applied. Change the text directly.",
};

// What a high-impact correction changes besides the thing it corrects, in the reader's words.
const IMPACT_LABELS = {
  negation: "a \"not\" or \"no\"",
  condition: "a condition or limit",
  uncertainty: "a word of doubt",
  commitment: "how firm a promise is",
  number: "a figure",
  date: "a date or time",
};

const list = (kinds) => {
  const names = kinds.map((kind) => IMPACT_LABELS[kind]).filter(Boolean);
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}` : names[0] || "the meaning";
};

/**
 * Changes that could alter the meaning, decided one at a time. There is no "accept all" on purpose.
 * Either decision can be reversed; both happen in the browser, with no AI request.
 *
 * A correction the server marks as high-impact (your own spoken correction that also changes a "not", a
 * condition, a doubt, a promise, a figure or a date) is not applied by "Accept" alone: it opens a second
 * step that shows both versions and what changes, and only "Yes, change it" applies it.
 */
export default function SuggestedCorrections({ items, disabled, onDecide }) {
  // The suggestion whose second confirmation is open, if any.
  const [confirming, setConfirming] = useState(null);
  const keepRef = useRef(null);
  const acceptRefs = useRef({});
  const returnTo = useRef(null);

  const asking = items.find((item) => item.id === confirming && item.status !== "accepted" && item.status !== "stale") || null;

  // The step opens on the safe choice. When it closes, the keyboard goes back to where it came from.
  useEffect(() => {
    if (asking) keepRef.current?.focus();
    else if (returnTo.current) {
      acceptRefs.current[returnTo.current]?.focus();
      returnTo.current = null;
    }
  }, [asking?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!items.length) return null;
  const open = undecided(items);

  const close = (id) => {
    returnTo.current = id;
    setConfirming(null);
  };
  const press = (item, status) => {
    // Pressing the chosen one again makes the suggestion undecided: that never needs a confirmation.
    if (item.status === status) return onDecide(item.id, "pending");
    if (status === "accepted" && item.highImpact?.length > 0) return setConfirming(item.id);
    if (confirming === item.id) setConfirming(null);
    return onDecide(item.id, status);
  };

  return (
    <section className="dictation-suggestions" aria-labelledby="dictation-suggestions-title" data-testid="dictation-suggestions">
      <h4 className="dictation-label" id="dictation-suggestions-title">
        Suggested corrections ({open ? `${open} of ${items.length} to decide` : "all decided"})
      </h4>
      <p className="dictation-hint">The AI suggests these. Nothing changes until you accept it.</p>
      <ul className="dictation-suggestion-list">
        {items.map((item) => {
          const stale = item.status === "stale";
          const impact = item.highImpact?.length > 0 && !stale ? item.highImpact : null;
          const isAsking = asking?.id === item.id;
          return (
            <li key={item.id} className={`dictation-suggestion is-${item.status}`} data-testid="dictation-suggestion" data-status={item.status}>
              <p className="dictation-suggestion-change">
                <span className="dictation-sr-only">Change</span> <span className="dictation-suggestion-from">{item.before}</span>{" "}
                <span aria-hidden="true">→</span><span className="dictation-sr-only">to</span>{" "}
                <strong className="dictation-suggestion-to">{item.proposed}</strong>
              </p>
              <p className="dictation-hint">
                <span className="dictation-suggestion-tag">{CATEGORY_LABELS[item.category] || CATEGORY_LABELS.wording}</span>{" "}
                {item.reason}
              </p>
              {item.alsoRemoves.length > 0 && !stale && (
                <p className="dictation-suggestion-loss" data-testid="dictation-also-removes">
                  Also removes: {item.alsoRemoves.map((word) => `"${word}"`).join(", ")}. Accept only if that is meant.
                </p>
              )}
              {impact && (
                <p className="dictation-suggestion-loss" data-testid="dictation-high-impact">
                  This changes {list(impact)}, so accepting it asks you to confirm once more.
                </p>
              )}
              <div className="dictation-suggestion-foot">
                {!stale && (
                  <div className="dictation-suggestion-actions" role="group" aria-label={`Change "${item.before}" to "${item.proposed}"?`}>
                    {[["accepted", "Accept", Check], ["rejected", "Reject", X]].map(([status, text, Icon]) => (
                      <button
                        key={status}
                        type="button"
                        className="dictation-suggestion-btn"
                        aria-pressed={item.status === status}
                        aria-expanded={status === "accepted" && impact ? isAsking : undefined}
                        aria-controls={status === "accepted" && impact ? `dictation-confirm-${item.id}` : undefined}
                        ref={status === "accepted" ? (node) => { acceptRefs.current[item.id] = node; } : undefined}
                        onClick={() => press(item, status)}
                        disabled={disabled}
                        data-testid={status === "accepted" ? "dictation-accept" : "dictation-reject"}
                      >
                        <Icon size={14} strokeWidth={2} aria-hidden="true" />
                        {text}
                      </button>
                    ))}
                  </div>
                )}
                <span className="dictation-suggestion-status" data-testid="dictation-suggestion-status">{STATUS_LABELS[item.status]}</span>
              </div>
              {isAsking && (
                <div
                  className="dictation-notice dictation-notice-warn dictation-confirm-impact"
                  id={`dictation-confirm-${item.id}`}
                  role="group"
                  aria-labelledby={`dictation-confirm-title-${item.id}`}
                  data-testid="dictation-confirm-impact"
                  data-dictation-inner-step
                  onKeyDown={(event) => {
                    // Escape leaves this step only. DictationDialog keeps the whole dialog open for it.
                    if (event.key === "Escape") {
                      event.stopPropagation();
                      event.preventDefault();
                      close(item.id);
                    }
                  }}
                >
                  <AlertTriangle size={15} strokeWidth={1.75} aria-hidden="true" />
                  <div>
                    <strong id={`dictation-confirm-title-${item.id}`}>Confirm this change of meaning.</strong>{" "}
                    It changes {list(impact || [])}. Nothing has been changed yet.
                    <dl className="dictation-confirm-versions">
                      <dt>Your words</dt>
                      <dd data-testid="dictation-confirm-original">{item.before}</dd>
                      <dt>After the change</dt>
                      <dd data-testid="dictation-confirm-proposed">{item.proposed}</dd>
                    </dl>
                    {item.alsoRemoves.length > 0 && (
                      <p className="dictation-hint">Removed with it: {item.alsoRemoves.map((word) => `"${word}"`).join(", ")}.</p>
                    )}
                    <div className="dictation-suggestion-actions">
                      <button
                        type="button"
                        className="dictation-suggestion-btn"
                        ref={keepRef}
                        onClick={() => close(item.id)}
                        disabled={disabled}
                        data-testid="dictation-confirm-cancel"
                      >
                        <X size={14} strokeWidth={2} aria-hidden="true" />
                        Keep my words
                      </button>
                      <button
                        type="button"
                        className="dictation-suggestion-btn"
                        onClick={() => {
                          close(item.id);
                          onDecide(item.id, "accepted", true);
                        }}
                        disabled={disabled}
                        data-testid="dictation-confirm-accept"
                      >
                        <Check size={14} strokeWidth={2} aria-hidden="true" />
                        Yes, change it
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
