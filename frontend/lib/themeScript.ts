/** The colour theme a person can choose; "system" follows the operating system. */
export type ThemeChoice = "light" | "dark" | "system";

export const THEME_STORAGE_KEY = "claims-agent-theme";
export const THEME_EVENT = "claims-agent-theme-change"; // tells the page a new choice was stored
export const DARK_QUERY = "(prefers-color-scheme: dark)";

/**
 * Runs in <head> before the first paint, so a saved choice never flashes the other colours. It puts the resolved
 * theme on <html data-theme> and keeps it right when the choice, the system or another browser tab changes.
 * It is the only place that decides which colours show.
 */
export const THEME_SCRIPT = `(function(){var q=window.matchMedia("${DARK_QUERY}");function apply(){var t=null;try{t=localStorage.getItem("${THEME_STORAGE_KEY}")}catch(e){}document.documentElement.dataset.theme=t==="light"||t==="dark"?t:q.matches?"dark":"light"}apply();q.addEventListener("change",apply);window.addEventListener("storage",apply);window.addEventListener("${THEME_EVENT}",apply)})()`;
