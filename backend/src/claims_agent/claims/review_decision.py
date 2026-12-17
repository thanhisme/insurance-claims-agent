"""What a person decided about a proposal."""
from dataclasses import dataclass
from enum import StrEnum


class ReviewOutcome(StrEnum):
    """The person's answer. Modify is an approval with a changed amount, see ReviewDecision.modified.
    FRAUD_REJECTED turns down a claim under fraud check, which has no proposal."""

    APPROVED = "approved"
    REJECTED = "rejected"
    FRAUD_REJECTED = "fraud_rejected"


@dataclass(frozen=True)
class ReviewDecision:
    """A decision on one proposal.

    Args:
        claim_id: the claim, for example "CL-1002" (str).
        outcome: approved or rejected (ReviewOutcome).
        reviewer_id: account id of the person (str).
        reviewer_role: the person's role (Role).
        approved_amount: amount in VND the person approved; 0 when rejected or when the proposal was a rejection (int >= 0).
        proposed_amount: the amount the agent proposed, kept so a change can be seen later (int >= 0).
        reason: why, required for a rejection; may be empty for an approval (str).
        decided_at: ISO 8601 time (str).
    """

    claim_id: str
    outcome: ReviewOutcome
    reviewer_id: str
    reviewer_role: str
    approved_amount: int
    proposed_amount: int
    reason: str
    decided_at: str

    @property
    def modified(self):
        """True when the person approved a different amount from the one proposed."""
        return self.outcome == ReviewOutcome.APPROVED and self.approved_amount != self.proposed_amount
