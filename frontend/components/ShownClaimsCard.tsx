import { STATUS_LABELS } from "@/lib/format";
import type { ShownClaims } from "@/lib/types";

/** The claim list the assistant was asked for, each id opening that claim. */
export function ShownClaimsCard({
  shown,
  onOpen,
  onClear,
}: {
  shown: ShownClaims;
  onOpen: (claimId: string) => void;
  onClear: () => void;
}) {
  const filters = [shown.status && STATUS_LABELS[shown.status], shown.fraud_flagged && "Flagged as fraud"].filter(Boolean);
  return (
    <section className="card">
      <h2 className="card-title">
        {filters.length > 0 ? filters.join(" · ") : "All claims"} <span className="count">{shown.claim_ids.length}</span>
        <button className="btn ml-auto" onClick={onClear}>
          Clear
        </button>
      </h2>
      {shown.claim_ids.length === 0 ? (
        <p className="text-sm text-zinc-500">No claim you may see matches.</p>
      ) : (
        <ul className="flex max-h-48 flex-wrap gap-2 overflow-y-auto">
          {shown.claim_ids.map((claimId) => (
            <li key={claimId}>
              <button className="btn" onClick={() => onOpen(claimId)}>
                {claimId}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
