import type { ReactNode } from "react";

export type DetailTab = "approvals" | "run" | "clauses" | "history";

const LABELS: Record<DetailTab, string> = {
  approvals: "Approvals",
  run: "Agent run",
  clauses: "Clauses",
  history: "History",
};

/**
 * The box beside the claim table: one view at a time, so nothing pushes the table away.
 * @param active - the view on screen.
 * @param onSelect - change the view.
 * @param waiting - proposals waiting for this person, shown on the approvals tab.
 * @param views - the content of every tab; all stay mounted, so typed text and scroll position survive a switch.
 */
export function DetailTabs({
  active,
  onSelect,
  waiting,
  views,
}: {
  active: DetailTab;
  onSelect: (tab: DetailTab) => void;
  waiting: number;
  views: Record<DetailTab, ReactNode>;
}) {
  const tabs = Object.keys(LABELS) as DetailTab[];
  return (
    <div className="flex min-w-0 flex-col gap-2 md:min-h-0">
      <div role="tablist" className="flex shrink-0 flex-wrap gap-1">
        {tabs.map((tab) => (
          <button key={tab} role="tab" aria-selected={active === tab} className={`btn px-2 ${active === tab ? "btn-primary" : ""}`} onClick={() => onSelect(tab)}>
            {LABELS[tab]}
            {tab === "approvals" && waiting > 0 && <span className="ml-1.5 rounded-full bg-orange-400 px-1.5 text-xs font-semibold text-zinc-950">{waiting}</span>}
          </button>
        ))}
      </div>
      {tabs.map((tab) => (
        <div key={tab} role="tabpanel" className={active === tab ? "md:min-h-0 md:flex-1 md:overflow-y-auto" : "hidden"}>
          {views[tab]}
        </div>
      ))}
    </div>
  );
}
