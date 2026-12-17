"use client";

import { useEffect, useState } from "react";

import { StatusCards } from "@/components/StatusCards";
import * as api from "@/lib/api";
import { formatDuration, formatPercent, formatUsd, formatVnd } from "@/lib/format";
import type { ClaimStatus, Dashboard } from "@/lib/types";

/** One headline number with what it counts. */
function Tile({ label, value, detail }: { label: string; value: string; detail: string }) {
  return (
    <div className="card">
      <p className="text-sm text-zinc-500">{label}</p>
      <p className="my-1 text-2xl font-semibold">{value}</p>
      <p className="text-xs text-zinc-500">{detail}</p>
    </div>
  );
}

/** The proposals this person may decide, longest waiting first. */
function Queue({ queue }: { queue: Dashboard["queue"] }) {
  return (
    <section className="card">
      <h2 className="card-title">
        Approval queue <span className="count">{queue.length}</span>
      </h2>
      {queue.length === 0 ? (
        <p className="text-sm text-zinc-500">Nothing is waiting for you.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-zinc-500">
              <tr>
                <th className="py-1 pr-3 font-medium">Claim</th>
                <th className="py-1 pr-3 font-medium">Proposal</th>
                <th className="py-1 pr-3 text-right font-medium">Amount</th>
                <th className="py-1 pr-3 font-medium">Approver</th>
                <th className="py-1 text-right font-medium">Waiting</th>
              </tr>
            </thead>
            <tbody>
              {queue.map((item) => (
                <tr key={item.claim_id} className="border-t border-zinc-200 dark:border-zinc-800">
                  <td className="whitespace-nowrap py-1.5 pr-3 font-semibold">{item.claim_id}</td>
                  <td className="py-1.5 pr-3">{item.decision}</td>
                  <td className="py-1.5 pr-3 text-right tabular-nums">{formatVnd(item.payout)}</td>
                  <td className="py-1.5 pr-3">{item.approver_role}</td>
                  <td className="py-1.5 text-right tabular-nums">{formatDuration(item.waiting_seconds)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/** What the model was used for on each day, newest first. */
function UsageTable({ days }: { days: Dashboard["usage_by_day"] }) {
  const count = new Intl.NumberFormat("en-US");
  return (
    <section className="card">
      <h2 className="card-title">AI use per day</h2>
      {days.length === 0 ? (
        <p className="text-sm text-zinc-500">No model has been called yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-zinc-500">
              <tr>
                <th className="py-1 pr-3 font-medium">Day</th>
                <th className="py-1 pr-3 text-right font-medium">Runs</th>
                <th className="py-1 pr-3 text-right font-medium">Model calls</th>
                <th className="py-1 pr-3 text-right font-medium">Tokens in</th>
                <th className="py-1 pr-3 text-right font-medium">Tokens out</th>
                <th className="py-1 text-right font-medium">Cost</th>
              </tr>
            </thead>
            <tbody>
              {days.map((item) => (
                <tr key={item.day} className="border-t border-zinc-200 tabular-nums dark:border-zinc-800">
                  <td className="whitespace-nowrap py-1.5 pr-3">{item.day}</td>
                  <td className="py-1.5 pr-3 text-right">{count.format(item.runs)}</td>
                  <td className="py-1.5 pr-3 text-right">{count.format(item.model_calls)}</td>
                  <td className="py-1.5 pr-3 text-right">{count.format(item.input_tokens)}</td>
                  <td className="py-1.5 pr-3 text-right">{count.format(item.output_tokens)}</td>
                  <td className="whitespace-nowrap py-1.5 text-right">{formatUsd(item.cost_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-xs text-zinc-500">
        Agent and assistant runs, at list price. A dash means the model has no known price.
      </p>
    </section>
  );
}

/**
 * The operations figures for one account. Give it a new `key` per account so old figures never show.
 * @param accountId - whose figures to load.
 * @param onError - show a failed load.
 * @param onOpenStatus - show the claims of one state in the work queue.
 */
export function DashboardPanel({
  accountId,
  onError,
  onOpenStatus,
}: {
  accountId: string;
  onError: (error: unknown) => void;
  onOpenStatus: (status: ClaimStatus) => void;
}) {
  const [figures, setFigures] = useState<Dashboard | null>(null);

  useEffect(() => {
    let stale = false;
    api
      .getDashboard(accountId)
      .then((loaded) => !stale && setFigures(loaded))
      .catch((caught) => !stale && onError(caught));
    return () => {
      stale = true;
    };
  }, [accountId, onError]);

  if (!figures) return <p className="py-16 text-center text-zinc-500">Loading the figures…</p>;

  const share = (count: number) => formatPercent(figures.decided ? count / figures.decided : null);
  const of = (count: number) => `${count} of ${figures.decided} decided claims`;
  const days = figures.average_days_to_decision;
  return (
    <div className="flex flex-col gap-5">
      <p className="text-sm text-zinc-500">Figures cover the claims your account may see.</p>
      <StatusCards counts={figures.status_counts} onSelect={onOpenStatus} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Tile label="Approved automatically" value={share(figures.auto_approved)} detail={of(figures.auto_approved)} />
        <Tile label="Approved by a person" value={share(figures.approved_by_person)} detail={of(figures.approved_by_person)} />
        <Tile label="Rejected" value={share(figures.rejected)} detail={of(figures.rejected)} />
        <Tile
          label="Proposals a person changed"
          value={formatPercent(figures.modified_share)}
          detail="of the decisions made by people"
        />
        <Tile
          label="Average time to decision"
          value={days === null ? "–" : `${days.toFixed(1)} days`}
          detail="from report, past decisions in the sample data"
        />
        <Tile label="Attack flags" value={String(figures.guardrail_flags)} detail="instructions or data requests in claim text" />
        <Tile label="Blocked by the gate" value={String(figures.blocked_actions)} detail="actions and payments it stopped" />
      </div>
      <Queue queue={figures.queue} />
      <UsageTable days={figures.usage_by_day} />
    </div>
  );
}
