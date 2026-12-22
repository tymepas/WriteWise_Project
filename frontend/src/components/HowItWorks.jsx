import { Copy, FileText, Inbox, PenLine, ShieldCheck, SlidersHorizontal, Sparkles } from "lucide-react";
import "./HowItWorks.css";

// The instructional content for both studios lives here, so it is written once.
export const WRITING_GUIDE = {
  id: "writing-guide",
  title: "How Writing Studio works",
  steps: [
    { icon: FileText,          title: "Add your text",         text: "Paste a draft, email or job post." },
    { icon: SlidersHorizontal, title: "Choose a writing mode", text: "Pick a mode, or let Auto decide." },
    { icon: Sparkles,          title: "Improve your writing",  text: "Processed by OpenAI. Avoid confidential text." },
    { icon: Copy,              title: "Review and copy",       text: "Check it, then copy or regenerate." },
  ],
};

export const CONVERSATION_GUIDE = {
  id: "conversation-guide",
  title: "How Conversation Studio works",
  layout: "row",
  steps: [
    { icon: Inbox,       title: "Understand the message",        text: "See what the sender is asking for." },
    { icon: PenLine,     title: "Draft a contextual reply",      text: "Say what you want in your own words." },
    { icon: ShieldCheck, title: "Preserve facts and constraints", text: "Your facts and limits are kept in a ledger." },
    { icon: Copy,        title: "Refine and copy",               text: "Adjust it by talking, then send it yourself." },
  ],
};

/**
 * Compact workflow guide for an empty workspace. It is rendered only while nothing has been
 * generated, so it never leaves an empty area behind. Steps appear once in sequence (no loops);
 * the global reduced-motion rule in App.css turns that off.
 * layout "grid": two columns that become one on narrow containers (side panels).
 * layout "row": four columns on wide screens, two on tablets, one on phones.
 */
export default function HowItWorks({ id, title, steps, layout = "grid" }) {
  return (
    <section className={`workflow-guide workflow-guide-${layout}`} aria-labelledby={`${id}-title`} data-testid={id}>
      <h2 id={`${id}-title`} className="workflow-title">{title}</h2>
      <ol className="workflow-steps">
        {steps.map(({ icon: Icon, title: stepTitle, text }, index) => (
          <li key={stepTitle} className="workflow-step" style={{ "--step": index }}>
            <span className="workflow-icon" aria-hidden="true">
              <Icon size={15} strokeWidth={1.75} />
            </span>
            <span className="workflow-step-body">
              <span className="workflow-step-number" aria-hidden="true">{String(index + 1).padStart(2, "0")}</span>
              <span className="workflow-step-title">{stepTitle}</span>
              <span className="workflow-step-text">{text}</span>
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
