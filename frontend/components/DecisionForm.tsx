"use client";

import { useState } from "react";

import { formatVnd } from "@/lib/format";
import type { Proposal } from "@/lib/types";

/**
 * The agent's proposal on one claim with Approve, Modify (a different amount) and Reject (with a reason).
 * Give it `key={claim id}`, so what was typed for one claim never reaches another.
 * @param proposal - what waits for this person.
 * @param onApprove - approve, with an amount only when it differs from the proposal.
 * @param onReject - reject with a reason.
 * @param onShowClauses - read the wording of the cited clauses.
 */
export function DecisionForm({
  proposal,
  onApprove,
  onReject,
  onShowClauses,
}: {
  proposal: Proposal;
  onApprove: (amount?: number) => void;
  onReject: (reason: string) => void;
  onShowClauses: () => void;
}) {
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  return (
    <section className="item border-orange-400 dark:border-orange-400">
      <h3 className="text-sm font-semibold">Waiting for your decision</h3>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <span className="badge badge-warn">{proposal.decision}</span>
        <span className="font-semibold tabular-nums">{formatVnd(proposal.payout)}</span>
        <span className="text-xs text-zinc-500">
          needs {proposal.approver_role} · rule {proposal.primary_rule}
        </span>
      </div>
      <p className="my-1.5 text-sm">{proposal.explanation}</p>
      {proposal.clause_refs.length > 0 && (
        <p className="text-xs text-zinc-500">
          Cites {proposal.clause_refs.join(", ")}{" "}
          <button className="cursor-pointer underline" onClick={onShowClauses}>
            read the wording
          </button>
        </p>
      )}
      <div className="mt-2 flex gap-2">
        <button className="btn btn-primary" onClick={() => onApprove()}>
          Approve
        </button>
        <input
          className="field flex-1"
          type="number"
          min={0}
          placeholder="new amount"
          value={amount}
          onChange={(event) => setAmount(event.target.value)}
        />
        <button className="btn" disabled={!amount} onClick={() => onApprove(Number(amount))}>
          Modify
        </button>
      </div>
      <div className="mt-2 flex gap-2">
        <input className="field flex-1" placeholder="reason for rejecting" value={reason} onChange={(event) => setReason(event.target.value)} />
        <button className="btn btn-danger" onClick={() => onReject(reason)}>
          Reject
        </button>
      </div>
    </section>
  );
}
