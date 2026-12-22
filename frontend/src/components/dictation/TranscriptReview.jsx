import { AlertTriangle, Check, Loader2, Sparkles } from "lucide-react";
import { diffWords, findSpokenCorrections, riskyChanges } from "@/lib/dictation/cleanup";
import { findCommitmentConflicts } from "@/lib/dictation/contradictions";
import { undecided } from "@/lib/dictation/corrections";
import SuggestedCorrections from "@/components/dictation/SuggestedCorrections";
import { hasLineBreaks } from "@/lib/dictation/insertion";
import { currentText } from "@/lib/dictation/state";

const formatNumber = (n) => n.toLocaleString("en-US");
const conflictKey = (c) => `${c.subject}\u0000${c.commits}\u0000${c.rulesOut}`;

const RISK_LABELS = {
  number: "numbers",
  negation: "negations",
  commitment: "commitments",
  uncertainty: "uncertainty",
  date: "dates or deadlines",
  condition: "conditions",
};
// Findings about the transcript itself (two similar names, two days for one thing, two figures that sound
// alike). The application's own word rules, shown apart from the checks on the AI's answer and from its notes.
const AMBIGUITY_KINDS = ["names", "days", "figures", "conflict", "scope", "object"];

function Comparison({ cleanup }) {
  const diff = diffWords(cleanup.source, cleanup.cleaned);
  const risky = cleanup.forbidden?.length ? riskyChanges(diff) : [];
  const unchanged = cleanup.source === cleanup.cleaned;
  const ambiguities = cleanup.flags.filter((flag) => AMBIGUITY_KINDS.includes(flag.kind));
  const answerFlags = cleanup.flags.filter((flag) => !AMBIGUITY_KINDS.includes(flag.kind));
  return (
    <div className="dictation-compare" data-testid="dictation-compare">
      <h4 className="dictation-label">Routine changes in the cleaned version</h4>
      {unchanged ? <p className="dictation-hint" data-testid="dictation-no-changes">None. The transcript needed no tidying.</p> : (
      <>
      <p className="dictation-diff" aria-describedby="dictation-diff-key">
        {diff.map((part, index) => {
          const key = `${index}-${part.type}`;
          const risk = part.risk ? ` is-risky` : "";
          if (part.type === "removed") {
            return <del key={key} className={`dictation-del${risk}`} title={part.risk ? `Removed (${RISK_LABELS[part.risk]})` : "Removed"}>{part.text} </del>;
          }
          if (part.type === "added") {
            return <ins key={key} className={`dictation-ins${risk}`} title={part.risk ? `Added (${RISK_LABELS[part.risk]})` : "Added"}>{part.text} </ins>;
          }
          return <span key={key}>{part.text} </span>;
        })}
      </p>
      <p className="dictation-hint" id="dictation-diff-key">
        Struck-through words were removed and underlined words were added. Punctuation and capitals may differ too.
      </p>
      </>
      )}
      {ambiguities.length > 0 && (
        <div className="dictation-notice dictation-notice-warn" data-testid="dictation-ambiguities">
          <AlertTriangle size={15} strokeWidth={1.75} aria-hidden="true" />
          <div>
            <strong>Places in your transcript to check</strong>
            <ul className="dictation-list">
              {ambiguities.map((flag) => <li key={flag.message}>{flag.message}</li>)}
            </ul>
            <span className="dictation-hint"> Found by simple word rules, not by the AI. Nothing was changed, and other unclear
              places may not be listed.</span>
          </div>
        </div>
      )}
      {(risky.length > 0 || answerFlags.length > 0) && (
        <div className="dictation-notice dictation-notice-warn" data-testid="dictation-risk">
          <AlertTriangle size={15} strokeWidth={1.75} aria-hidden="true" />
          <div>
            {risky.length > 0 ? (
              <>
                <strong>The cleaned version cannot be used.</strong>
                <span> It changed {risky.map((kind) => RISK_LABELS[kind]).join(", ")}, which a cleanup must not do. Use your transcript.</span>
              </>
            ) : <strong>Automatic checks on the AI's answer</strong>}
            {answerFlags.length > 0 && (
              <ul className="dictation-list">
                {answerFlags.map((flag) => <li key={flag.message}>{flag.message}</li>)}
              </ul>
            )}
            <span className="dictation-hint"> These checks compare words. They cannot confirm that the meaning is unchanged.</span>
          </div>
        </div>
      )}
      {cleanup.corrections.length > 0 && (
        <div className="dictation-notes" data-testid="dictation-corrections">
          <h4 className="dictation-label">Possible spoken corrections</h4>
          <ul className="dictation-list">
            {cleanup.corrections.map((c) => (
              <li key={`${c.original}-${c.proposed}`}>
                "{c.original}" {c.proposed && <>may mean "{c.proposed}"</>}{c.reason && <span className="dictation-hint"> ({c.reason})</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {cleanup.notes.length > 0 && (
        <div className="dictation-notes" data-testid="dictation-review-notes">
          <h4 className="dictation-label">Notes from the cleanup</h4>
          <ul className="dictation-list">{cleanup.notes.map((note) => <li key={note}>{note}</li>)}</ul>
        </div>
      )}
      {cleanup.secretsRedacted > 0 && (
        <p className="dictation-hint">
          {cleanup.secretsRedacted} possible secret{cleanup.secretsRedacted === 1 ? " was" : "s were"} replaced before the
          text was sent for cleanup.
        </p>
      )}
    </div>
  );
}

export default function TranscriptReview({
  state, target, insertion, status, label, replaceSelection, onReplaceSelection, correctionsChecked,
  onCorrectionsChecked, cleanupExhausted = false, onEdit, onChoose, onDecide, onCleanUp, onStopCleanup, onInsert, onCancel,
}) {
  const cleaning = state.phase === "cleaning";
  // Offered while the server allows it and this session's cleanup cap has not been reported spent.
  // A provider rate limit or outage leaves it offered, so the user can try again later.
  const cleanupOffered = status.cleanupAvailable && !cleanupExhausted && !state.cleanup;
  const text = currentText(state);
  const suggestions = state.suggestions?.[state.choice] ?? [];
  const open = undecided(suggestions);
  const elsewhere = state.choice === "original" && !suggestions.length && state.suggestions?.cleaned.length > 0;
  const corrections = findSpokenCorrections(text);
  const allCorrections = findSpokenCorrections(text, { limit: Infinity });
  const unlisted = allCorrections.length - corrections.length;
  // Recognition can turn "No, wait" into ordinary words, so conflicts are checked on meaning too.
  const conflicts = findCommitmentConflicts(text);
  // In Conversation Studio the user's words count as authority for commitments, so the review is
  // stricter there:
  //  A. a possible spoken correction must be acknowledged;
  //  B. a conflicting commitment must be resolved in the text itself. No checkbox can resolve it:
  //     a commitment left in the intention authorises the same promise in the reply, because
  //     Conversation Studio's commitment check accepts any promise the user's words support.
  // Both are re-evaluated on every edit, and the acknowledgement covers exactly what was shown.
  const sensitive = Boolean(target?.commitmentSensitive);
  const correctionsSignature = JSON.stringify(allCorrections);
  const correctionsAcknowledged = allCorrections.length === 0 || correctionsChecked === correctionsSignature;
  const unresolved = sensitive ? conflicts : [];
  const reviewComplete = !sensitive || (correctionsAcknowledged && unresolved.length === 0);

  // Selects a conflicting statement in the transcript so the user can delete or reword it.
  // It only selects: nothing is removed or chosen for the user.
  const selectInTranscript = (clause) => {
    const area = document.getElementById("dictation-transcript");
    const start = area ? area.value.indexOf(clause) : -1;
    if (start < 0) return;
    area.focus();
    area.setSelectionRange(start, start + clause.length);
  };
  const over = insertion?.overBy > 0;
  const canInsert = !cleaning && insertion && !insertion.blocked && insertion.fits && reviewComplete;
  const maxLength = target?.maxLength;

  return (
    <div className="dictation-review" data-testid="dictation-review">
      {state.mock && (
        <p className="dictation-notice dictation-notice-warn" data-testid="dictation-mock-note">
          Demo data: this text was not produced by speech recognition.
        </p>
      )}
      <p className="dictation-hint dictation-review-warning">
        Speech recognition can mishear. Check numbers, names, dates, negations (not, can't), deadlines, commitments
        and any spoken corrections before you insert.
      </p>

      {state.cleanup && (
        <fieldset className="dictation-choice" data-testid="dictation-choice">
          <legend className="dictation-label">Which version do you want to use?</legend>
          <label>
            <input type="radio" name="dictation-version" checked={state.choice === "original"} onChange={() => onChoose("original")} disabled={cleaning} />
            Original transcript
          </label>
          <label>
            <input type="radio" name="dictation-version" checked={state.choice === "cleaned"} onChange={() => onChoose("cleaned")} disabled={cleaning || state.cleanup.forbidden?.length > 0} />
            Cleaned version {state.cleanup.mock && <span className="dictation-badge">Demo data</span>}
          </label>
        </fieldset>
      )}

      <div className="dictation-field">
        <label className="dictation-label" htmlFor="dictation-transcript">
          {state.choice === "cleaned" ? "Cleaned transcript" : "Transcript"} (you can edit it)
        </label>
        <textarea
          id="dictation-transcript"
          className="dictation-textarea"
          value={text}
          onChange={(e) => onEdit(e.target.value)}
          disabled={cleaning}
          rows={5}
          aria-describedby="dictation-capacity"
          data-autofocus
          data-testid="dictation-transcript"
        />
        <p id="dictation-capacity" className={`dictation-capacity${over ? " is-over" : ""}`} aria-live="polite" data-testid="dictation-capacity">
          {formatNumber(insertion?.insert.length ?? 0)} characters
          {insertion && Number.isFinite(maxLength) && !over && <> · {formatNumber(insertion.available)} available in {label}</>}
          {over && (
            <> · <strong>{formatNumber(insertion.overBy)} over the {formatNumber(maxLength)}-character limit.</strong> Shorten the
              transcript to insert it. Nothing has been cut.</>
          )}
        </p>
      </div>

      {state.cleanup && <SuggestedCorrections items={suggestions} disabled={cleaning} onDecide={onDecide} />}
      {elsewhere && (
        <p className="dictation-hint" data-testid="dictation-suggestions-elsewhere">
          The suggested corrections can be applied in the cleaned version.
        </p>
      )}

      {target && !target.multiline && hasLineBreaks(text) && (
        <p className="dictation-hint" data-testid="dictation-single-line">
          {label} is a single line, so line breaks will become spaces.
        </p>
      )}
      {insertion?.changed && (
        <p className="dictation-notice" data-testid="dictation-changed">
          {label} changed after you started dictating, so the transcript will be added at the end instead of at your
          cursor. Nothing you typed will be replaced.
        </p>
      )}
      {insertion?.hasSelection && (
        <label className="dictation-check">
          <input type="checkbox" checked={replaceSelection} onChange={(e) => onReplaceSelection(e.target.checked)} data-testid="dictation-replace" />
          Replace the text you selected ({formatNumber(insertion.selectionLength)} characters) instead of inserting after it
        </label>
      )}

      {corrections.length > 0 && (
        <div className="dictation-notice dictation-notice-warn" data-testid="dictation-spoken-corrections">
          <AlertTriangle size={15} strokeWidth={1.75} aria-hidden="true" />
          <div>
            <strong>This may include a spoken correction.</strong> Make sure the text says only what you mean:
            <ul className="dictation-list">
              {corrections.map((c) => <li key={c}>{c}</li>)}
              {unlisted > 0 && <li data-testid="dictation-more-corrections">and {unlisted} more. Read the whole transcript.</li>}
            </ul>
            {sensitive && (
              <label className="dictation-check" data-testid="dictation-confirm">
                <input
                  type="checkbox"
                  checked={correctionsAcknowledged}
                  onChange={(e) => onCorrectionsChecked(e.target.checked ? correctionsSignature : null)}
                  data-testid="dictation-confirm-corrections"
                />
                I have checked the possible corrections. The text says what I mean, and promises nothing I did not intend.
              </label>
            )}
          </div>
        </div>
      )}

      {conflicts.length > 0 && (
        <div className="dictation-notice dictation-notice-warn" data-testid="dictation-conflicts">
          <AlertTriangle size={15} strokeWidth={1.75} aria-hidden="true" />
          <div>
            <strong>{sensitive ? "Conflicting commitments to resolve." : "This may contain conflicting commitments."}</strong>{" "}
            One part commits to something another part rules out. Speech recognition may have missed a correction such
            as "no, wait". {sensitive ? (
              <>
                Edit the transcript so it says only what you mean: delete the statement you did not mean, or, if both
                belong, say how they relate (for example, "The client expects Friday, but we cannot commit to
                Friday"). A commitment left in this text can be promised on your behalf.
              </>
            ) : "Edit the text so it keeps only what you mean."}
            <ul className="dictation-list">
              {conflicts.map((c) => (
                <li key={conflictKey(c)} data-testid="dictation-conflict">
                  <strong>{c.subject}:</strong> "{c.commits}" but "{c.rulesOut}"
                  {sensitive && (
                    <span className="dictation-conflict-actions">
                      {[["commits", c.commitsClause], ["rules out", c.rulesOutClause]].map(([role, clause]) => (
                        text.includes(clause) && (
                          <button
                            key={role}
                            type="button"
                            className="dictation-link-btn"
                            onClick={() => selectInTranscript(clause)}
                            disabled={cleaning}
                            aria-label={`Select the statement that ${role} ${c.subject} in the transcript: ${clause}`}
                            data-testid={`dictation-select-${role === "commits" ? "commitment" : "refusal"}`}
                          >
                            Select "{role === "commits" ? "commits" : "rules out"}" statement
                          </button>
                        )
                      ))}
                    </span>
                  )}
                </li>
              ))}
            </ul>
            <span className="dictation-hint">
              An automatic check: it can miss conflicts, can flag statements that are fine, and cannot decide which part
              you meant. No warning does not mean there is no conflict.
            </span>
          </div>
        </div>
      )}

      {state.cleanup && <Comparison cleanup={state.cleanup} />}

      {cleaning && (
        <p className="dictation-status" role="status" data-testid="dictation-cleaning">
          <Loader2 size={15} className="spin" strokeWidth={1.75} aria-hidden="true" />
          Cleaning up the transcript. Your original stays as it is.
        </p>
      )}
      {state.cleanupError && (
        <p className="dictation-notice dictation-notice-error" role="alert" data-testid="dictation-cleanup-error">
          {state.cleanupError}
        </p>
      )}
      {insertion?.blocked && (
        <p className="dictation-notice dictation-notice-error" role="alert" data-testid="dictation-blocked">{insertion.blocked}</p>
      )}

      <details className="dictation-raw">
        <summary>Transcript as recognised</summary>
        <p data-testid="dictation-raw">{state.raw}</p>
      </details>

      {!reviewComplete && !cleaning && (
        <p className="dictation-hint" id="dictation-insert-reason" data-testid="dictation-insert-reason">
          {unresolved.length > 0
            ? `To insert, resolve ${unresolved.length === 1 ? "the conflicting commitment" : `${unresolved.length} conflicting commitments`} above by editing the transcript.`
            : "To insert, confirm that you have checked the possible corrections above."}
        </p>
      )}
      {open > 0 && !cleaning && (
        <p className="dictation-hint" data-testid="dictation-undecided">
          {open === 1 ? "1 suggestion is" : `${open} suggestions are`} undecided. You can still use the transcript: your own
          words stay there.
        </p>
      )}
      <div className="dictation-actions">
        <button
          type="button"
          className="dictation-btn-primary"
          onClick={onInsert}
          disabled={!canInsert}
          aria-describedby={!reviewComplete && !cleaning ? "dictation-insert-reason" : undefined}
          data-testid="dictation-insert"
        >
          <Check size={15} strokeWidth={1.75} aria-hidden="true" />
          Use transcript
        </button>
        {cleanupOffered && !cleaning && (
          <button type="button" className="dictation-btn-secondary" onClick={onCleanUp} data-testid="dictation-cleanup">
            <Sparkles size={14} strokeWidth={1.75} aria-hidden="true" />
            Clean up transcript
          </button>
        )}
        {cleaning && (
          <button type="button" className="dictation-btn-secondary" onClick={onStopCleanup} data-testid="dictation-stop-cleanup">
            Stop cleanup
          </button>
        )}
        <button type="button" className="dictation-btn-secondary" onClick={onCancel} data-testid="dictation-cancel">Cancel</button>
      </div>
      {cleanupOffered && (
        <p className="dictation-hint">
          Cleanup sends the transcript text to OpenAI to remove filler sounds and add punctuation. Anything that could
          change the meaning is only suggested, for you to accept or reject.
        </p>
      )}
      {status.cleanupAvailable && !state.cleanup && cleanupExhausted && (
        <p className="dictation-hint" data-testid="dictation-cleanup-unavailable">
          Cleanup is unavailable: the cleanup limit for this server session has been reached. You can still edit and
          use the transcript.
        </p>
      )}
      <p className="dictation-hint">Using the transcript only fills {label}. Nothing is generated or sent until you choose to.</p>
    </div>
  );
}
