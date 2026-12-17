import type { View } from "@/lib/types";

const VIEWS = [
  { id: "claims", label: "Work queue", help: "Claims by status. Read one, run the agent and decide what waits for you." },
  { id: "dashboard", label: "Reports", help: "Figures over your claims: how they were decided, what waits, and AI use and cost." },
] as const satisfies readonly { id: View; label: string; help: string }[];

/**
 * The two screens of the workspace as tabs in the header; resting on a tab, or focusing it, says what the screen is for.
 * @param view - the screen shown.
 * @param onSelect - change the screen.
 */
export function MainTabs({ view, onSelect }: { view: View; onSelect: (view: View) => void }) {
  return (
    // Pulled down over the header's padding, so the line under the open tab sits on the header's border.
    <nav className="-mb-3 mr-auto flex gap-1 self-end">
      {VIEWS.map((item) => (
        <div key={item.id} className="group relative">
          <button
            className={`-mb-px cursor-pointer whitespace-nowrap border-b-2 px-3 pb-3 pt-1 text-sm ${
              view === item.id
                ? "border-blue-500 font-semibold"
                : "border-transparent text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100"
            }`}
            aria-current={view === item.id ? "page" : undefined}
            aria-describedby={`view-help-${item.id}`}
            onClick={() => onSelect(item.id)}
          >
            {item.label}
          </button>
          <p
            id={`view-help-${item.id}`}
            role="tooltip"
            className="pointer-events-none absolute left-1/2 top-full z-20 mt-2 hidden w-56 -translate-x-1/2 rounded-md border border-zinc-300 bg-white px-3 py-2 text-xs text-zinc-800 shadow-lg group-has-focus-visible:block group-hover:block dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100"
          >
            {item.help}
          </p>
        </div>
      ))}
    </nav>
  );
}
