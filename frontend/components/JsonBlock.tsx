import { useSyncExternalStore } from "react";
import { darkStyles, defaultStyles, JsonView } from "react-json-view-lite";
import "react-json-view-lite/dist/index.css";

const DARK_QUERY = "(prefers-color-scheme: dark)";
const OPEN_LEVELS = 3; // enough to show each item of a list inside the result

/** Follow the system colour scheme, which the rest of the page also follows. */
function useDarkScheme(): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const query = window.matchMedia(DARK_QUERY);
      query.addEventListener("change", onChange);
      return () => query.removeEventListener("change", onChange);
    },
    () => window.matchMedia(DARK_QUERY).matches,
    () => false,
  );
}

/** The object or list a text holds as JSON, or null when it is something else. */
function parseStructured(text: string): object | null {
  try {
    const parsed: unknown = JSON.parse(text);
    return typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

/**
 * Show a tool's input or output: structured data as a foldable, coloured tree, any other text as it is.
 * @param value - an object, or a text that may hold JSON.
 */
export function JsonBlock({ value }: { value: unknown }) {
  const dark = useDarkScheme();
  const data = typeof value === "string" ? parseStructured(value) : (value as object | null);
  if (!data) {
    return <pre className="mt-1 whitespace-pre-wrap break-words rounded bg-zinc-50 p-2 text-xs dark:bg-zinc-950">{String(value)}</pre>;
  }
  return (
    <div className="mt-1 overflow-x-auto break-words rounded font-mono text-xs">
      <JsonView data={data} style={dark ? darkStyles : defaultStyles} shouldExpandNode={(level) => level < OPEN_LEVELS} />
    </div>
  );
}
