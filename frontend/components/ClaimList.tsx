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
    <section>
      <h2>
        Claims <span className="count">{claims.length}</span>
      </h2>
      <ul className="list scroll-box">
        {claims.map((claim) => (
          <li key={claim.claim_id}>
            <div className="item-head">
              <button className="link claim-id" onClick={() => onSelect(claim.claim_id)}>
                {claim.claim_id}
              </button>
              <span className="badge">{claim.incident_type}</span>
              <span className="muted">quote {formatVnd(claim.repair_quote_amount)}</span>
            </div>
            <div className="description">{claim.description}</div>
            <button className="primary" disabled={busyClaimId !== null} onClick={() => onRun(claim.claim_id)}>
              {busyClaimId === claim.claim_id ? "Agent is working…" : "Run agent"}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
