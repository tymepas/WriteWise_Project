import { useState } from "react";
import { Copy, Check, RefreshCw, CheckCircle, Zap, AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { toast } from "sonner";

function copyToClipboard(text, onSuccess) {
  const doCopy = () => {
    toast.success("Copied to clipboard");
    onSuccess();
  };
  if (navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(text).then(doCopy).catch(() => {
      const el = document.createElement("textarea");
      el.value = text;
      document.body.appendChild(el);
      el.select();
      document.execCommand("copy");
      document.body.removeChild(el);
      doCopy();
    });
  } else {
    const el = document.createElement("textarea");
    el.value = text;
    document.body.appendChild(el);
    el.select();
    document.execCommand("copy");
    document.body.removeChild(el);
    doCopy();
  }
}

function CopyBtn({ text, testId }) {
  const [copied, setCopied] = useState(false);
  const handle = () =>
    copyToClipboard(text, () => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  return (
    <Button
      data-testid={testId || "copy-btn"}
      variant="outline"
      size="sm"
      onClick={handle}
      className="copy-btn"
    >
      {copied ? (
        <><Check size={13} strokeWidth={1.5} />Copied</>
      ) : (
        <><Copy size={13} strokeWidth={1.5} />Copy</>
      )}
    </Button>
  );
}

function OutputCard({ label, text, testId, accent }) {
  return (
    <div className="output-block">
      <div className="output-header">
        <div className={`output-block-label ${accent ? "label-accent" : ""}`}>{label}</div>
        <CopyBtn text={text} testId={testId} />
      </div>
      <Card className="output-card">
        <CardContent className="output-content">
          <pre className="output-text">{text}</pre>
        </CardContent>
      </Card>
    </div>
  );
}

function ScoreBar({ label, score }) {
  const pct = Math.min(Math.max(score, 0), 10) * 10;
  return (
    <div className="score-item" data-testid={`score-${label.toLowerCase()}`}>
      <div className="score-header">
        <span className="score-label">{label}</span>
        <span className="score-value">
          {score}<span className="score-max">/10</span>
        </span>
      </div>
      <div className="score-bar-bg">
        <div className="score-bar-fill" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

// What kind of statement a finding is, in the user's words. None of them says that the text was checked as a whole.
const FINDING_LABELS = {
  confirmed_difference: "Differs from your text",
  unsupported_addition: "Not in your text",
  possible_change: "May have changed",
};

// Findings of the server's word rules (reliability stage 4). They point at something to check; the text is never
// changed because of them, and their absence is never shown as "verified".
function IntegrityFindings({ findings }) {
  return (
    <div className="integrity-section" data-testid="integrity-findings" role="region" aria-labelledby="integrity-title">
      <div className="integrity-title" id="integrity-title">
        <AlertTriangle size={14} strokeWidth={1.75} aria-hidden="true" />
        Check before you use this
      </div>
      <ul className="integrity-list">
        {findings.map((finding, i) => (
          <li key={i} className={`integrity-item integrity-${finding.severity === "high" ? "high" : "medium"}`} data-testid="integrity-finding">
            <span className="integrity-tags">
              <span className="integrity-tag">{FINDING_LABELS[finding.certainty] || "Please check"}</span>
              {finding.variation && <span className="integrity-version">{finding.variation} version</span>}
            </span>
            <span className="integrity-message">{finding.message}</span>
            {finding.output_quote && (
              <span className="integrity-quote"><span className="integrity-quote-label">In the result:</span> “{finding.output_quote}”</span>
            )}
            {finding.source_quote && (
              <span className="integrity-quote"><span className="integrity-quote-label">In your text:</span> “{finding.source_quote}”</span>
            )}
          </li>
        ))}
      </ul>
      <p className="integrity-footnote" data-testid="integrity-footnote">
        These are automatic word comparisons of figures, dates, "not", conditions and promises. They can be wrong and
        they can miss changes, so please read the result yourself. The result was not altered.
      </p>
    </div>
  );
}

export default function OutputSection({ result, onRegenerate, loading }) {
  const { output, variations, detected_mode, why_good_fit, evaluation, unchanged } = result;
  const findings = Array.isArray(result.integrity_findings)
    ? result.integrity_findings.filter((f) => f && typeof f.message === "string" && f.message)
    : [];

  return (
    <section className="output-section" data-testid="output-section">
      {/* Auto-detected mode badge */}
      {detected_mode && (
        <div className="detected-badge" data-testid="detected-mode">
          <Zap size={11} strokeWidth={1.5} />
          Auto-detected: <strong>{detected_mode}</strong> mode
        </div>
      )}

      {/* Single output */}
      {output && !variations && (
        <div className="output-single" data-testid="single-output">
          <div className="output-header">
            <div className="input-label">Result</div>
            <div className="output-actions">
              <Button
                data-testid="regenerate-btn"
                variant="outline"
                size="sm"
                onClick={onRegenerate}
                disabled={loading}
                className="copy-btn"
              >
                <RefreshCw size={13} strokeWidth={1.5} />
                Regenerate
              </Button>
              <CopyBtn text={output} testId="copy-btn" />
            </div>
          </div>
          <Card className="output-card" data-testid="output-card">
            <CardContent className="output-content">
              <pre className="output-text">{output}</pre>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Variations */}
      {variations && variations.length > 0 && (
        <div className="variations-section" data-testid="variations-section">
          <div className="section-header-row">
            <div className="input-label">3 Variations</div>
            <Button
              data-testid="regenerate-btn"
              variant="outline"
              size="sm"
              onClick={onRegenerate}
              disabled={loading}
              className="copy-btn"
            >
              <RefreshCw size={13} strokeWidth={1.5} />
              Regenerate
            </Button>
          </div>
          <div className="variations-list">
            {variations.map((v, i) => (
              <OutputCard
                key={i}
                label={v.label}
                text={v.output}
                testId={`copy-btn-${v.label.toLowerCase()}`}
                accent={i === 0}
              />
            ))}
          </div>
        </div>
      )}

      {/* The text came back as the user wrote it (reliability stage 5). */}
      {unchanged === true && output && !variations && (
        <p className="unchanged-note" data-testid="unchanged-note" role="status">
          Nothing was changed: this is your text as you wrote it.
        </p>
      )}

      {findings.length > 0 && <IntegrityFindings findings={findings} />}

      {/* Why Good Fit */}
      {why_good_fit && why_good_fit.length > 0 && (
        <div className="why-fit-section" data-testid="why-good-fit">
          <div className="input-label">Why you're a strong fit</div>
          <div className="why-fit-card">
            {why_good_fit.map((bullet, i) => (
              <div key={i} className="why-fit-bullet">
                <CheckCircle size={14} strokeWidth={1.5} className="bullet-icon" />
                <span>{bullet}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Evaluation */}
      {evaluation && (
        <div className="evaluation-section" data-testid="evaluation-section">
          <div className="input-label" title="Scores are the AI's own assessment of this output">AI self-check</div>
          <div className="scores-grid">
            <ScoreBar label="Clarity" score={evaluation.clarity} />
            <ScoreBar label="Professionalism" score={evaluation.professionalism} />
            {/* Only scored when a profile was provided. */}
            {evaluation.personalization != null && (
              <ScoreBar label="Personalization" score={evaluation.personalization} />
            )}
          </div>
          {evaluation.suggestion && (
            <p className="eval-suggestion" data-testid="eval-suggestion">
              {evaluation.suggestion}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
