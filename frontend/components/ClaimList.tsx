import { formatVnd } from "@/lib/format";
import type { ClaimSummary } from "@/lib/types";

/** The claims this person may see, each with a button that lets the agent handle it. */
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
  return (
    <section className="card">
      <h2 className="card-title">
        Claims <span className="count">{claims.length}</span>
      </h2>
      <ul className="flex max-h-[70vh] flex-col gap-2 overflow-y-auto pr-1">
        {claims.map((claim) => (
          <li key={claim.claim_id} className="item">
            <div className="flex flex-wrap items-center gap-2">
              <button className="cursor-pointer font-semibold hover:underline" onClick={() => onSelect(claim.claim_id)}>
                {claim.claim_id}
              </button>
              <span className="badge">{claim.incident_type}</span>
              <span className="text-xs text-zinc-500">quote {formatVnd(claim.repair_quote_amount)}</span>
            </div>
            <p className="my-1.5 text-sm">{claim.description}</p>
            <button className="btn btn-primary" disabled={busyClaimId !== null} onClick={() => onRun(claim.claim_id)}>
              {busyClaimId === claim.claim_id ? "Agent is working…" : "Run agent"}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
