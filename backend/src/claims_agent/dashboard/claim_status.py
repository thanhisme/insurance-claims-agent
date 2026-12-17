"""Where a claim stands now: the claim table plus what happened in this system."""
from enum import StrEnum

from claims_agent.claims.review_decision import ReviewOutcome


class ClaimStatus(StrEnum):
    """Every state the dashboard counts; the first five also appear in the claim table."""

    SUBMITTED = "submitted"
    PAID = "paid"
    REJECTED = "rejected"
    FRAUD_REVIEW = "fraud_review"
    WITHDRAWN = "withdrawn"
    WAITING_APPROVAL = "waiting_approval"
    APPROVED_UNPAID = "approved_unpaid"  # approved by a person, the payment was stopped or has not run


def is_denial(decision):
    """Tell whether a person's decision turns the claim down.

    Args:
        decision: the person's decision (ReviewDecision).
    Returns:
        bool: True when they rejected a proposed payment or a claim under fraud check, or approved a proposed denial.
    """
    if decision.outcome == ReviewOutcome.FRAUD_REJECTED:
        return True
    if decision.outcome == ReviewOutcome.REJECTED:
        return decision.proposed_amount > 0
    return decision.approved_amount == 0 and decision.proposed_amount == 0


def current_status(overview, waiting, paid, decision):
    """Name the state of one claim.

    Args:
        overview: the claim's bookkeeping facts (ClaimOverview).
        waiting: a proposal waits for a person (bool).
        paid: the system issued a payment (bool).
        decision: the latest decision made in this system (ReviewDecision or None).
    Returns:
        ClaimStatus: a claim the table already closed keeps that status, but one under fraud check can still be rejected. A denial that a person refused
        is not a decision yet, so the claim counts as submitted.
    """
    if overview.status not in (ClaimStatus.SUBMITTED, ClaimStatus.FRAUD_REVIEW):
        return ClaimStatus(overview.status)
    if paid:
        return ClaimStatus.PAID
    # A person's "no" closes the claim, flagged or not, unless a newer proposal waits
    if not waiting and decision is not None and is_denial(decision):
        return ClaimStatus.REJECTED
    if overview.fraud_flag or overview.status == ClaimStatus.FRAUD_REVIEW:
        return ClaimStatus.FRAUD_REVIEW
    if waiting:
        return ClaimStatus.WAITING_APPROVAL
    if decision is None:
        return ClaimStatus.SUBMITTED
    return ClaimStatus.APPROVED_UNPAID if decision.outcome == ReviewOutcome.APPROVED else ClaimStatus.SUBMITTED


# Nothing is left for the agent to do on these
CLOSED_STATUSES = frozenset({ClaimStatus.PAID, ClaimStatus.REJECTED, ClaimStatus.WITHDRAWN})


def agent_may_run(overview, status, waiting):
    """Tell whether another agent run could still change the claim, so no model call is wasted.

    Args:
        overview: the claim's bookkeeping facts (ClaimOverview).
        status: where the claim stands (ClaimStatus).
        waiting: a proposal waits for a person (bool); a flagged claim can wait while its status is fraud review.
    Returns:
        bool: False when the claim is closed or waits for a person, or left "submitted" before this system ran.
    """
    return overview.status == ClaimStatus.SUBMITTED and not waiting and status not in CLOSED_STATUSES
