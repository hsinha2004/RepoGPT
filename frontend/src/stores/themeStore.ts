import { create } from "zustand";

export type Theme = "light" | "dark";
const KEY = "repogpt-theme";

/** The saved choice, else the system setting. index.html runs the same rule before first paint. */
export function initialTheme(): Theme {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // Storage blocked (private mode): fall through to the system setting.
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

interface ThemeState {
  theme: Theme;
  toggle: () => void;
}

export const useThemeStore = create<ThemeState>((set, get) => ({
  theme: initialTheme(),
  toggle: () => {
    const next: Theme = get().theme === "dark" ? "light" : "dark";
    const apply = () => {
      document.documentElement.dataset.theme = next;
      set({ theme: next });
    };
    try {
      localStorage.setItem(KEY, next);
    } catch {
      // Not saved; the switch still applies for this visit.
    }
    // Cross-fade the whole page where the browser supports it; instant elsewhere and with reduced motion.
    const reduce = window.matchMedia?.(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    if (document.startViewTransition && !reduce)
      document.startViewTransition(apply);
    else apply();
  },
}));
