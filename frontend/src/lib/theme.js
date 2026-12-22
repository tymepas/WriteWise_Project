import { useCallback, useEffect, useState } from "react";

// Only the theme choice is stored. Conversations and text are never written to storage.
export const THEME_STORAGE_KEY = "writewise.theme";
export const THEME_OPTIONS = ["light", "dark", "system"];
const DARK_QUERY = "(prefers-color-scheme: dark)";
const THEME_COLORS = { light: "#FAF7F2", dark: "#191715" };

function storedPreference() {
  try {
    const value = window.localStorage.getItem(THEME_STORAGE_KEY);
    return THEME_OPTIONS.includes(value) ? value : "light"; // Light for first-time visitors
  } catch {
    return "light"; // Storage can be unavailable (private mode); the app still works.
  }
}

function resolve(preference) {
  if (preference !== "system") return preference;
  return window.matchMedia?.(DARK_QUERY).matches ? "dark" : "light";
}

// The same three steps as the inline script in public/index.html, which runs before first paint.
let switchTimer;

function apply(resolved) {
  const root = document.documentElement;
  if (root.getAttribute("data-theme") !== resolved) {
    // Change every colour at once instead of letting each element fade at its own pace.
    root.classList.add("theme-switching");
    window.clearTimeout(switchTimer);
    switchTimer = window.setTimeout(() => root.classList.remove("theme-switching"), 120);
  }
  root.setAttribute("data-theme", resolved);
  root.classList.toggle("dark", resolved === "dark"); // Tailwind / shadcn components
  root.style.colorScheme = resolved;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", THEME_COLORS[resolved]);
}

/** Theme preference ("light" | "dark" | "system") and the theme actually shown ("light" | "dark"). */
export function useTheme() {
  const [preference, setPreferenceState] = useState(storedPreference);
  const [resolved, setResolved] = useState(() => resolve(preference));

  useEffect(() => {
    const update = () => {
      const next = resolve(preference);
      setResolved(next);
      apply(next);
    };
    update();
    if (preference !== "system") return undefined;
    // Follow the operating system while "System" is selected.
    const media = window.matchMedia?.(DARK_QUERY);
    media?.addEventListener?.("change", update);
    return () => media?.removeEventListener?.("change", update);
  }, [preference]);

  const setPreference = useCallback((next) => {
    if (!THEME_OPTIONS.includes(next)) return;
    setPreferenceState(next);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // Not saved; the choice still applies until the page is closed.
    }
  }, []);

  return { preference, resolved, setPreference };
}
