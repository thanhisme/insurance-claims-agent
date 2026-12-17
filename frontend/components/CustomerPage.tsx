import { GuideLink } from "@/components/GuideLink";
import { UserMenu } from "@/components/UserMenu";
import { formatVnd } from "@/lib/format";
import type { CustomerStatus, MyClaims } from "@/lib/types";

const STATUS: Record<CustomerStatus, { label: string; badge: string }> = {
  in_review: { label: "In review", badge: "badge" },
  paid: { label: "Paid", badge: "badge badge-ok" },
  rejected: { label: "Rejected", badge: "badge badge-blocked" },
  withdrawn: { label: "Withdrawn", badge: "badge badge-warn" },
};

/** What a signed-in customer sees: where each of their own claims stands. Nothing here can change a claim. */
export function CustomerPage({ record, onSignOut }: { record: MyClaims; onSignOut: () => void }) {
  return (
    <>
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-zinc-200 bg-white px-5 py-3 dark:border-zinc-800 dark:bg-zinc-900">
        <h1 className="text-lg font-semibold">My claims</h1>
        <div className="flex items-center gap-2">
          <GuideLink />
          <UserMenu label={record.full_name} onSignOut={onSignOut} />
        </div>
      </header>
      <main className="mx-auto max-w-2xl p-5">
        <section className="card">
          <h2 className="card-title">
            Claims <span className="count">{record.claims.length}</span>
          </h2>
          {record.claims.length === 0 ? (
            <p className="text-sm text-zinc-500">You have no claims.</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {record.claims.map((claim) => (
                <li key={claim.claim_id} className="item flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-semibold">
                      {claim.claim_id} <span className="font-normal capitalize">· {claim.incident_type}</span>
                    </p>
                    <p className="text-xs text-zinc-500">
                      Incident {claim.incident_date} · reported {claim.reported_date}
                    </p>
                  </div>
                  <div className="text-right">
                    <span className={STATUS[claim.status].badge}>{STATUS[claim.status].label}</span>
                    {claim.paid_amount !== null && <p className="mt-1 text-sm">{formatVnd(claim.paid_amount)}</p>}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </>
  );
}
