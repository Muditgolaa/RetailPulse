import { create } from "zustand";

export type Theme = "light" | "dark";
const KEY = "rp-theme";

// index.html has already set data-theme before the first paint; start from that.
const current = (): Theme => (document.documentElement.dataset.theme === "dark" ? "dark" : "light");

function apply(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // private mode or blocked storage: the theme still applies for this visit
  }
}

type ThemeState = { theme: Theme; toggle: () => void };

export const useTheme = create<ThemeState>((set, get) => ({
  theme: current(),
  toggle: () => {
    const theme: Theme = get().theme === "dark" ? "light" : "dark";
    apply(theme);
    set({ theme });
  },
}));
