import { useSyncExternalStore } from "react";

import { DARK_QUERY, THEME_EVENT, THEME_STORAGE_KEY, type ThemeChoice } from "@/lib/themeScript";

/** Call back whenever the theme may have changed. The head script registered first, so the page is already updated. */
function subscribe(onChange: () => void) {
  const query = window.matchMedia(DARK_QUERY);
  query.addEventListener("change", onChange);
  window.addEventListener("storage", onChange);
  window.addEventListener(THEME_EVENT, onChange);
  return () => {
    query.removeEventListener("change", onChange);
    window.removeEventListener("storage", onChange);
    window.removeEventListener(THEME_EVENT, onChange);
  };
}

/** The stored choice, "system" when there is none or storage is closed. */
function storedChoice(): ThemeChoice {
  try {
    const stored = localStorage.getItem(THEME_STORAGE_KEY);
    return stored === "light" || stored === "dark" ? stored : "system";
  } catch {
    return "system";
  }
}

/** What the person chose. */
export function useThemeChoice(): ThemeChoice {
  return useSyncExternalStore(subscribe, storedChoice, () => "system");
}

/** Whether the page is dark right now, for parts that cannot use CSS to follow it. */
export function useDarkTheme(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => document.documentElement.dataset.theme === "dark",
    () => false,
  );
}

/** Keep a choice for this browser and apply it at once. */
export function chooseTheme(choice: ThemeChoice) {
  try {
    localStorage.setItem(THEME_STORAGE_KEY, choice);
  } catch {
    // A browser that refuses storage keeps following the system.
  }
  window.dispatchEvent(new Event(THEME_EVENT));
}
