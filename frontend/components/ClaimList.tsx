import { useState } from "react";

import { formatVnd, STATUS_LABELS } from "@/lib/format";
import type { ClaimStatus, ClaimSummary } from "@/lib/types";

/** The tabs, in the order work flows. Withdrawn claims never reach this list. */
const TABS: ClaimStatus[] = ["submitted", "waiting_approval", "fraud_review", "approved_unpaid", "paid", "rejected"];

/**
 * The claims this person may see, one status at a time.
 * @param claims - every claim of the work list, each with its status.
 * @param busyClaimId - the claim the agent is working on, null when idle; all run buttons wait for it.
 * @param onRun - let the agent handle a claim; offered only where the claim says it can still change.
 * @param onSelect - show the history of a claim.
 */
export function ClaimList({
  claims,
  busyClaimId,
  onRun,
  onSelect,
}: {
  claims: ClaimSummary[];
  busyClaimId: string | null;
  onRun: (claimId: string) => void;
  onSelect: (claimId: string) => void;
}) {
  const [tab, setTab] = useState<ClaimStatus>("submitted");
  const shown = claims.filter((claim) => claim.status === tab);
  return (
    <section className="card">
      <h2 className="card-title">
        Claims <span className="count">{claims.length}</span>
      </h2>
      <div className="mb-3 flex flex-wrap gap-2">
        {TABS.map((status) => (
          <button
            key={status}
            className={`btn ${tab === status ? "btn-primary" : ""}`}
            aria-pressed={tab === status}
            onClick={() => setTab(status)}
          >
            {STATUS_LABELS[status]} <span className="tabular-nums opacity-70">{claims.filter((c) => c.status === status).length}</span>
          </button>
        ))}
      </div>
      {shown.length === 0 && <p className="text-sm text-zinc-500">No claim has this status.</p>}
      {/* Keyed by tab, so each tab starts at its top. */}
      <ul key={tab} className="flex max-h-[70vh] flex-col gap-2 overflow-y-auto pr-1">
        {shown.map((claim) => (
          <li key={claim.claim_id} className="item">
            <div className="flex flex-wrap items-center gap-2">
              <button className="cursor-pointer font-semibold hover:underline" onClick={() => onSelect(claim.claim_id)}>
                {claim.claim_id}
              </button>
              <span className="badge">{claim.incident_type}</span>
              <span className="text-xs text-zinc-500">quote {formatVnd(claim.repair_quote_amount)}</span>
            </div>
            <p className="my-1.5 text-sm">{claim.description}</p>
            {claim.can_run ? (
              <button className="btn btn-primary" disabled={busyClaimId !== null} onClick={() => onRun(claim.claim_id)}>
                {busyClaimId === claim.claim_id ? "Agent is working…" : "Run agent"}
              </button>
            ) : (
              claim.status === "fraud_review" && <p className="text-xs text-zinc-500">Waiting for a person to decide.</p>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
