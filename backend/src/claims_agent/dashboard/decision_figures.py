"""How claims were decided: automatically, by a person, or turned down, and how long it took."""
from dataclasses import dataclass
from enum import StrEnum

from claims_agent.claims.review_decision import ReviewOutcome
from claims_agent.dashboard.claim_status import is_denial
from claims_agent.identity import SYSTEM_IDENTITY


class DecisionKind(StrEnum):
    """How one claim was decided."""

    AUTO_APPROVED = "auto_approved"
    APPROVED = "approved"  # a person approved the proposal as it was
    MODIFIED = "modified"  # a person approved a different amount
    REJECTED = "rejected"


PAST_DECISION_KINDS = {"approve": DecisionKind.APPROVED, "modify": DecisionKind.MODIFIED, "reject": DecisionKind.REJECTED}


@dataclass(frozen=True)
class DecisionFigures:
    """Counts of decided claims.

    Args:
        auto_approved: approved and paid with no person (int).
        approved_by_person: approved by a person, changed or not (int).
        rejected: turned down (int).
        modified: of the approved ones, those where a person changed the amount (int).
    """

    auto_approved: int
    approved_by_person: int
    rejected: int
    modified: int

    @property
    def total(self):
        """All decided claims (int)."""
        return self.auto_approved + self.approved_by_person + self.rejected

    @property
    def modified_share(self):
        """Part of the decisions made by people that changed the amount (float 0 to 1), None when there are none."""
        by_people = self.approved_by_person + self.rejected
        return self.modified / by_people if by_people else None


def kind_of_past(past):
    """Classify a decision from the sample tables.

    Args:
        past: the decision (PastDecision).
    Returns:
        DecisionKind: an approval by SYSTEM is automatic.
    """
    if past.decided_by == SYSTEM_IDENTITY.user_id:
        return DecisionKind.AUTO_APPROVED
    return PAST_DECISION_KINDS[past.decision]


def kind_of_review(decision):
    """Classify a decision made in this system.

    Args:
        decision: the decision (ReviewDecision).
    Returns:
        DecisionKind or None: None when a person refused a proposed denial, which leaves the claim undecided.
    """
    if decision.reviewer_id == SYSTEM_IDENTITY.user_id:
        return DecisionKind.AUTO_APPROVED
    if is_denial(decision):
        return DecisionKind.REJECTED
    if decision.outcome == ReviewOutcome.REJECTED:
        return None
    return DecisionKind.MODIFIED if decision.modified else DecisionKind.APPROVED


def count_decisions(kinds):
    """Add up the decisions.

    Args:
        kinds: one entry per decided claim (iterable of DecisionKind).
    Returns:
        DecisionFigures: the counts.
    """
    kinds = list(kinds)
    modified = kinds.count(DecisionKind.MODIFIED)
    return DecisionFigures(kinds.count(DecisionKind.AUTO_APPROVED), kinds.count(DecisionKind.APPROVED) + modified,
                           kinds.count(DecisionKind.REJECTED), modified)
