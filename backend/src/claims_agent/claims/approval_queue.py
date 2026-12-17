"""Proposals waiting for a person to approve, reject or modify them."""
from dataclasses import dataclass
from typing import Optional, Protocol


@dataclass(frozen=True)
class ApprovalRequest:
    """One proposal waiting for a decision.

    Args:
        claim_id: the claim, for example "CL-1002" (str).
        decision: what the agent proposes (ApprovalDecision).
        payout: amount in VND computed by code, 0 for a rejection (int >= 0).
        approver_role: the lowest role allowed to decide (ApproverRole).
        primary_rule: the rule that decided the outcome, for example "R12b" (str).
        clause_refs: policy clauses cited, for example ["DK-1.1"] (list[str]).
        explanation: the agent's reason for the person (str).
        submitted_by: account id of who submitted it (str).
        submitted_at: ISO 8601 time (str).
    """

    claim_id: str
    decision: str
    payout: int
    approver_role: str
    primary_rule: str
    clause_refs: tuple
    explanation: str
    submitted_by: str
    submitted_at: str


class ApprovalQueue(Protocol):
    """Where proposals wait (a database table in production)."""

    def pending_for(self, claim_id):
        """Return the proposal waiting on a claim.

        Args:
            claim_id: for example "CL-1002" (str).
        Returns:
            ApprovalRequest or None: the waiting proposal, None when nothing waits.
        """

    def submit(self, request):
        """Add a proposal to the queue.

        Args:
            request: the proposal (ApprovalRequest).
        Raises:
            ValueError: if a proposal is already waiting on that claim.
        """

    def all_pending(self):
        """Return every waiting proposal.

        Returns:
            list[ApprovalRequest]: in the order they were submitted.
        """

    def resolve(self, claim_id, decision):
        """Take the waiting proposal off the queue and keep the person's decision.

        Args:
            claim_id: for example "CL-1002" (str).
            decision: what the person decided (ReviewDecision).
        Raises:
            KeyError: if nothing is waiting on that claim.
        """

    def decide_without_proposal(self, claim_id, decision):
        """Keep a person's decision on a claim that has no proposal waiting.

        Args:
            claim_id: for example "CL-1002" (str).
            decision: what the person decided (ReviewDecision).
        Raises:
            ValueError: if a proposal waits on the claim, or a decision with this outcome is already kept for it.
        """

    def decision_for(self, claim_id):
        """Return the person's decision on a claim.

        Args:
            claim_id: for example "CL-1002" (str).
        Returns:
            ReviewDecision or None: None when no decision was made.
        """

    def latest_decisions(self):
        """Return the latest decision of every claim that has one.

        Returns:
            dict[str, ReviewDecision]: by claim id.
        """
