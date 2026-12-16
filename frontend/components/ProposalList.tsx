"use client";

import { useState } from "react";

import { formatVnd } from "@/lib/format";
import type { Proposal } from "@/lib/types";

/** The proposals this person may decide, with Approve, Modify (a different amount) and Reject (with a reason). */
export function ProposalList({
  proposals,
  onApprove,
  onReject,
}: {
  proposals: Proposal[];
  onApprove: (claimId: string, amount?: number) => void;
  onReject: (claimId: string, reason: string) => void;
}) {
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [reasons, setReasons] = useState<Record<string, string>>({});

  return (
    <section>
      <h2>
        Waiting for your decision <span className="count">{proposals.length}</span>
      </h2>
      {proposals.length === 0 && <p className="muted">Nothing is waiting for you.</p>}
      <ul className="list">
        {proposals.map((proposal) => (
          <li key={proposal.claim_id}>
            <div className="item-head">
              <span className="claim-id">{proposal.claim_id}</span>
              <span className="badge warn">{proposal.decision}</span>
              <span className="amount">{formatVnd(proposal.payout)}</span>
              <span className="muted">
                needs {proposal.approver_role} · rule {proposal.primary_rule}
              </span>
            </div>
            <div className="description">{proposal.explanation}</div>
            <div className="row">
              <button className="primary" onClick={() => onApprove(proposal.claim_id)}>
                Approve
              </button>
              <input
                type="number"
                min={0}
                placeholder="new amount"
                value={amounts[proposal.claim_id] ?? ""}
                onChange={(event) => setAmounts({ ...amounts, [proposal.claim_id]: event.target.value })}
              />
              <button
                disabled={!amounts[proposal.claim_id]}
                onClick={() => onApprove(proposal.claim_id, Number(amounts[proposal.claim_id]))}
              >
                Modify
              </button>
            </div>
            <div className="row">
              <input
                placeholder="reason for rejecting"
                value={reasons[proposal.claim_id] ?? ""}
                onChange={(event) => setReasons({ ...reasons, [proposal.claim_id]: event.target.value })}
              />
              <button className="danger" onClick={() => onReject(proposal.claim_id, reasons[proposal.claim_id] ?? "")}>
                Reject
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
