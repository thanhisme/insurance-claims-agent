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
        bool: True when they rejected a proposed payment, or approved a proposed denial.
    """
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
        ClaimStatus: a claim the table already closed keeps that status. A denial that a person refused
        is not a decision yet, so the claim counts as submitted.
    """
    if overview.status != ClaimStatus.SUBMITTED:
        return ClaimStatus(overview.status)
    if paid:
        return ClaimStatus.PAID
    if overview.fraud_flag:
        return ClaimStatus.FRAUD_REVIEW
    if waiting:
        return ClaimStatus.WAITING_APPROVAL
    if decision is None:
        return ClaimStatus.SUBMITTED
    if is_denial(decision):
        return ClaimStatus.REJECTED
    return ClaimStatus.APPROVED_UNPAID if decision.outcome == ReviewOutcome.APPROVED else ClaimStatus.SUBMITTED
