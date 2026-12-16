"use client";

import { useState } from "react";

import { formatVnd } from "@/lib/format";
import type { Proposal } from "@/lib/types";

/** The proposals this person may decide, with Approve, Modify (a different amount), Reject (with a reason) and the cited clauses. */
export function ProposalList({
  proposals,
  onApprove,
  onReject,
  onShowClauses,
}: {
  proposals: Proposal[];
  onApprove: (claimId: string, amount?: number) => void;
  onReject: (claimId: string, reason: string) => void;
  onShowClauses: (claimId: string) => void;
}) {
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [reasons, setReasons] = useState<Record<string, string>>({});

  return (
    <section className="card">
      <h2 className="card-title">
        Waiting for your decision <span className="count">{proposals.length}</span>
      </h2>
      {proposals.length === 0 && <p className="text-sm text-zinc-500">Nothing is waiting for you.</p>}
      <ul className="flex flex-col gap-2">
        {proposals.map((proposal) => (
          <li key={proposal.claim_id} className="item">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold">{proposal.claim_id}</span>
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
                <button className="cursor-pointer underline" onClick={() => onShowClauses(proposal.claim_id)}>
                  read the wording
                </button>
              </p>
            )}
            <div className="mt-2 flex gap-2">
              <button className="btn btn-primary" onClick={() => onApprove(proposal.claim_id)}>
                Approve
              </button>
              <input
                className="field flex-1"
                type="number"
                min={0}
                placeholder="new amount"
                value={amounts[proposal.claim_id] ?? ""}
                onChange={(event) => setAmounts({ ...amounts, [proposal.claim_id]: event.target.value })}
              />
              <button
                className="btn"
                disabled={!amounts[proposal.claim_id]}
                onClick={() => onApprove(proposal.claim_id, Number(amounts[proposal.claim_id]))}
              >
                Modify
              </button>
            </div>
            <div className="mt-2 flex gap-2">
              <input
                className="field flex-1"
                placeholder="reason for rejecting"
                value={reasons[proposal.claim_id] ?? ""}
                onChange={(event) => setReasons({ ...reasons, [proposal.claim_id]: event.target.value })}
              />
              <button className="btn btn-danger" onClick={() => onReject(proposal.claim_id, reasons[proposal.claim_id] ?? "")}>
                Reject
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
