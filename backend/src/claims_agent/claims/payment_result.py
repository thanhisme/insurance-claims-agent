"""What happened when a payment was attempted."""
from dataclasses import dataclass
from enum import StrEnum


class PaymentStatus(StrEnum):
    """The outcome of one attempt to pay a claim."""

    PAID = "paid"
    ALREADY_PAID = "already_paid"  # the claim had been paid before; nothing new was paid
    BLOCKED = "blocked"  # the policy gate refused
    NOT_PAYABLE = "not_payable"  # there is no approved amount to pay


@dataclass(frozen=True)
class PaymentResult:
    """The answer of the payment step.

    Args:
        claim_id: the claim (str).
        status: what happened (PaymentStatus).
        amount: VND paid, or already paid; 0 when nothing was paid (int >= 0).
        message: short explanation for a person (str).
    """

    claim_id: str
    status: PaymentStatus
    amount: int
    message: str
