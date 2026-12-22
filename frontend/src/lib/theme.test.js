import { act, renderHook } from "@testing-library/react";
import { THEME_STORAGE_KEY, useTheme } from "@/lib/theme";

const root = () => document.documentElement;

test("first-time visitors get Light, even when the system is dark, and nothing is stored", () => {
  global.setSystemDark(true);
  const { result } = renderHook(() => useTheme());
  expect(result.current).toMatchObject({ preference: "light", resolved: "light" });
  expect(root()).toHaveAttribute("data-theme", "light");
  expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBeNull();
});

test("Dark applies the dark palette and the Tailwind dark class, and is stored", () => {
  const { result } = renderHook(() => useTheme());
  act(() => result.current.setPreference("dark"));
  expect(result.current.resolved).toBe("dark");
  expect(root()).toHaveAttribute("data-theme", "dark");
  expect(root()).toHaveClass("dark");
  expect(root().style.colorScheme).toBe("dark");
  expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
});

test("a stored choice is restored", () => {
  window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
  const { result } = renderHook(() => useTheme());
  expect(result.current).toMatchObject({ preference: "dark", resolved: "dark" });
});

test("an invalid stored value falls back to Light", () => {
  window.localStorage.setItem(THEME_STORAGE_KEY, "purple");
  const { result } = renderHook(() => useTheme());
  expect(result.current.preference).toBe("light");
});

test("System follows the operating system while selected, and stops when another option is chosen", () => {
  const { result } = renderHook(() => useTheme());
  act(() => result.current.setPreference("system"));
  expect(result.current.resolved).toBe("light");

  act(() => global.setSystemDark(true));
  expect(result.current.resolved).toBe("dark");
  expect(root()).toHaveAttribute("data-theme", "dark");

  act(() => result.current.setPreference("light"));
  act(() => global.setSystemDark(false));
  act(() => global.setSystemDark(true));
  expect(result.current.resolved).toBe("light");
});

test("unknown preferences are ignored", () => {
  const { result } = renderHook(() => useTheme());
  act(() => result.current.setPreference("sepia"));
  expect(result.current.preference).toBe("light");
  expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBeNull();
});
