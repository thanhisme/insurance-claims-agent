"use client";

import { useEffect, useState } from "react";

import * as api from "@/lib/api";
import { formatDuration, formatPercent, formatUsd, formatVnd, STATUS_LABELS } from "@/lib/format";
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

/** Claims in each status as horizontal bars of one hue, each with its number. */
function StatusBars({ counts }: { counts: Record<ClaimStatus, number> }) {
  const largest = Math.max(1, ...Object.values(counts));
  return (
    <section className="card">
      <h2 className="card-title">Claims by status</h2>
      <ul className="grid grid-cols-[max-content_1fr_max-content] items-center gap-x-3 gap-y-2 text-sm">
        {(Object.keys(STATUS_LABELS) as ClaimStatus[]).map((status) => (
          <li key={status} className="contents">
            <span>{STATUS_LABELS[status]}</span>
            <span className="border-l border-zinc-300 dark:border-zinc-700">
              <span
                className="block h-2 rounded-r bg-blue-600 dark:bg-blue-500"
                style={{ width: `${(100 * counts[status]) / largest}%` }}
              />
            </span>
            <span className="text-right tabular-nums">{counts[status]}</span>
          </li>
        ))}
      </ul>
    </section>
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

/** The operations overview for one account. Give it a new `key` per account so old figures never show. */
export function DashboardPanel({ accountId, onError }: { accountId: string; onError: (error: unknown) => void }) {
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
      <div className="grid grid-cols-1 items-start gap-5 md:grid-cols-2">
        <StatusBars counts={figures.status_counts} />
        <Queue queue={figures.queue} />
      </div>
      <UsageTable days={figures.usage_by_day} />
    </div>
  );
}
