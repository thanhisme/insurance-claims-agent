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
      <h2>Claims ({claims.length})</h2>
      <ul className="list scroll-box">
        {claims.map((claim) => (
          <li key={claim.claim_id}>
            <button className="link" onClick={() => onSelect(claim.claim_id)}>
              {claim.claim_id}
            </button>{" "}
            <span className="muted">
              {claim.incident_type}, quote {formatVnd(claim.repair_quote_amount)}
            </span>
            <div className="description">{claim.description}</div>
            <button disabled={busyClaimId !== null} onClick={() => onRun(claim.claim_id)}>
              {busyClaimId === claim.claim_id ? "Agent is working…" : "Run agent"}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
