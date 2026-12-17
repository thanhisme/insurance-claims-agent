import { AMOUNT_HEADINGS, STATUS_FILLS } from "@/components/statusStyles";
import { formatVnd, STATUS_LABELS } from "@/lib/format";
import type { ClaimStatus, ClaimSummary } from "@/lib/types";

/**
 * The claims of one state as a table.
 * @param status - the state shown.
 * @param claims - the claims in that state.
 * @param busyClaimId - the claim the agent is working on, null when idle; all run buttons wait for it.
 * @param openClaimId - the claim shown beside the table, its row is marked.
 * @param decidable - ids of the claims this person can decide, offered for review.
 * @param onRun - let the agent handle a claim; offered only where the claim says it can still change.
 * @param onSelect - open a claim beside the table.
 */
export function ClaimTable({
  status,
  claims,
  busyClaimId,
  openClaimId,
  decidable,
  onRun,
  onSelect,
}: {
  status: ClaimStatus;
  claims: ClaimSummary[];
  busyClaimId: string | null;
  openClaimId: string | null;
  decidable: Set<string>;
  onRun: (claimId: string) => void;
  onSelect: (claimId: string) => void;
}) {
  const amountHeading = AMOUNT_HEADINGS[status];
  const actions = claims.some((claim) => claim.can_run || decidable.has(claim.claim_id));
  return (
    <section className="card @container min-w-0 md:flex md:min-h-0 md:flex-col">
      <h2 className="card-title">
        <span className={`rounded-full px-3 py-0.5 ${STATUS_FILLS[status]}`}>{STATUS_LABELS[status]}</span>
        <span className="count">{claims.length}</span>
      </h2>
      {claims.length === 0 ? (
        <p className="text-sm text-zinc-500">No claim is here.</p>
      ) : (
        // Keyed by state, so each state starts at its top.
        <div key={status} className="max-h-[70vh] overflow-auto md:max-h-none md:min-h-0 md:flex-1">
          <table className="w-full text-left text-sm">
            <thead className="sticky top-0 bg-white text-xs text-zinc-500 dark:bg-zinc-900">
              <tr>
                <th className="py-1 pr-3 font-medium">Claim</th>
                <th className="py-1 pr-3 font-medium">Incident</th>
                <th className="hidden py-1 pr-3 text-right font-medium @xl:table-cell">Quote</th>
                {amountHeading && <th className="py-1 pr-3 text-right font-medium">{amountHeading}</th>}
                {actions && <th className="py-1 font-medium">
                  <span className="sr-only">Action</span>
                </th>}
              </tr>
            </thead>
            <tbody>
              {claims.map((claim) => (
                <tr
                  key={claim.claim_id}
                  className={`border-t border-zinc-200 align-top dark:border-zinc-800 ${claim.claim_id === openClaimId ? "bg-blue-50 dark:bg-blue-950/40" : ""}`}
                >
                  <td className="whitespace-nowrap py-2 pr-3">
                    <button className="cursor-pointer font-semibold underline-offset-2 hover:underline" onClick={() => onSelect(claim.claim_id)}>
                      {claim.claim_id}
                    </button>
                  </td>
                  <td className="min-w-36 py-2 pr-3">
                    <span className="badge">{claim.incident_type}</span>
                    {/* A narrow table has no room for its own quote column. */}
                    <span className="ml-2 text-xs text-zinc-500 @xl:hidden">quote {formatVnd(claim.repair_quote_amount)}</span>
                    <p className="mt-1 line-clamp-2" title={claim.description}>
                      {claim.description}
                    </p>
                  </td>
                  <td className="hidden whitespace-nowrap py-2 pr-3 text-right tabular-nums @xl:table-cell">{formatVnd(claim.repair_quote_amount)}</td>
                  {amountHeading && (
                    <td className="whitespace-nowrap py-2 pr-3 text-right tabular-nums">
                      {claim.amount === null ? "–" : formatVnd(claim.amount)}
                    </td>
                  )}
                  {actions && (
                    <td className="py-2 text-right">
                      {claim.can_run ? (
                        <button className="btn btn-primary whitespace-nowrap" disabled={busyClaimId !== null} onClick={() => onRun(claim.claim_id)}>
                          {busyClaimId === claim.claim_id ? "Working…" : "Run agent"}
                        </button>
                      ) : decidable.has(claim.claim_id) ? (
                        <button className="btn whitespace-nowrap" onClick={() => onSelect(claim.claim_id)}>
                          Review
                        </button>
                      ) : (
                        <span className="text-xs text-zinc-500">With a person</span>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
