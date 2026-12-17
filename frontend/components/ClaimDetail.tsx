import type { ReactNode } from "react";

import { AMOUNT_HEADINGS, STATUS_FILLS } from "@/components/statusStyles";
import { formatVnd, STATUS_LABELS } from "@/lib/format";
import type { ClaimSummary } from "@/lib/types";

export type DetailTab = "claim" | "run" | "clauses" | "history";

const TAB_LABELS: Record<DetailTab, string> = {
  claim: "Claim",
  run: "Agent run",
  clauses: "Clauses",
  history: "History",
};

/**
 * Everything about the claim picked in the table: a heading and one tab of content at a time.
 * @param claim - the picked claim.
 * @param active - the tab on screen.
 * @param onSelect - change the tab.
 * @param decisionWaits - this person has something to decide, marked on the first tab.
 * @param views - the content of every tab; all stay mounted, so typed text and scroll position survive a switch.
 */
export function ClaimDetail({
  claim,
  active,
  onSelect,
  decisionWaits,
  views,
}: {
  claim: ClaimSummary;
  active: DetailTab;
  onSelect: (tab: DetailTab) => void;
  decisionWaits: boolean;
  views: Record<DetailTab, ReactNode>;
}) {
  const tabs = Object.keys(TAB_LABELS) as DetailTab[];
  const amountHeading = AMOUNT_HEADINGS[claim.status];
  return (
    <section className="card flex min-w-0 flex-col md:min-h-0 md:flex-1">
      <header className="flex shrink-0 flex-wrap items-center gap-2">
        <h2 className="text-base font-semibold">{claim.claim_id}</h2>
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${STATUS_FILLS[claim.status]}`}>{STATUS_LABELS[claim.status]}</span>
        <span className="badge">{claim.incident_type}</span>
        {amountHeading && claim.amount !== null && (
          <span className="ml-auto text-sm tabular-nums">
            {amountHeading} <span className="font-semibold">{formatVnd(claim.amount)}</span>
          </span>
        )}
      </header>
      <div role="tablist" className="mt-3 flex shrink-0 border-b border-zinc-200 dark:border-zinc-800">
        {tabs.map((tab) => (
          <button
            key={tab}
            role="tab"
            aria-selected={active === tab}
            className={`-mb-px cursor-pointer whitespace-nowrap border-b-2 px-3 py-1.5 text-sm ${
              active === tab
                ? "border-blue-500 font-semibold"
                : "border-transparent text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100"
            }`}
            onClick={() => onSelect(tab)}
          >
            {TAB_LABELS[tab]}
            {tab === "claim" && decisionWaits && (
              <span className="ml-1.5 inline-block size-2 rounded-full bg-orange-400" title="Waiting for your decision" />
            )}
          </button>
        ))}
      </div>
      {tabs.map((tab) => (
        // Keyed by claim too, so a newly picked claim starts at the top.
        <div key={`${claim.claim_id}-${tab}`} role="tabpanel" className={active === tab ? "pt-3 md:min-h-0 md:flex-1 md:overflow-y-auto" : "hidden"}>
          {views[tab]}
        </div>
      ))}
    </section>
  );
}
