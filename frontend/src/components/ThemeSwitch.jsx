import { Monitor, Moon, Sun } from "lucide-react";

const OPTIONS = [
  { id: "light",  label: "Light theme",  icon: Sun },
  { id: "dark",   label: "Dark theme",   icon: Moon },
  { id: "system", label: "Match system theme", icon: Monitor },
];

/** Compact Light / Dark / System selector. A radio group, so arrow keys move between options. */
export default function ThemeSwitch({ value, onChange }) {
  const handleKeyDown = (event) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const index = OPTIONS.findIndex((option) => option.id === value);
    const next = OPTIONS[(index + step + OPTIONS.length) % OPTIONS.length];
    onChange(next.id);
    event.currentTarget.querySelector(`[data-theme-option="${next.id}"]`)?.focus();
  };

  return (
    <div className="theme-switch" role="radiogroup" aria-label="Theme" onKeyDown={handleKeyDown} data-testid="theme-switch">
      {OPTIONS.map(({ id, label, icon: Icon }) => (
        <button
          key={id}
          type="button"
          role="radio"
          aria-checked={value === id}
          aria-label={label}
          title={label}
          tabIndex={value === id ? 0 : -1}
          className="theme-switch-btn"
          data-theme-option={id}
          data-testid={`theme-${id}`}
          onClick={() => onChange(id)}
        >
          <Icon size={14} strokeWidth={1.75} aria-hidden="true" />
        </button>
      ))}
    </div>
  );
}
