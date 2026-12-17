import { HoverTip } from "@/components/HoverTip";
import type { View } from "@/lib/types";
import { VIEWS } from "@/lib/views";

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
          <HoverTip id={`view-help-${item.id}`}>{item.description}</HoverTip>
        </div>
      ))}
    </nav>
  );
}
