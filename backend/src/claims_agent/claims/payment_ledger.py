"""The record of payments that were issued; a claim is paid at most once."""
from dataclasses import dataclass
from typing import Protocol


class AlreadyPaidError(ValueError):
    """The claim already has a payment."""


@dataclass(frozen=True)
class PaymentRecord:
    """One payment order.

    Args:
        claim_id: the claim that was paid, for example "CL-1002" (str).
        amount: amount in VND (int > 0).
        approved_by: account id of the person whose approval allowed it (str).
        issued_by: account id of who issued it, for example "SYSTEM" (str).
        issued_at: ISO 8601 time (str).
    """

    claim_id: str
    amount: int
    approved_by: str
    issued_by: str
    issued_at: str


class PaymentLedger(Protocol):
    """Where payment orders are kept (the claim_payments table in production)."""

    def issue(self, record):
        """Store a payment order, unless the claim already has one.

        Must be atomic: when two callers issue for the same claim at once, exactly one succeeds.

        Args:
            record: the payment (PaymentRecord).
        Raises:
            AlreadyPaidError: if the claim already has a payment.
        """

    def payment_for(self, claim_id):
        """Return the payment of a claim.

        Args:
            claim_id: for example "CL-1002" (str).
        Returns:
            PaymentRecord or None: None when the claim has not been paid.
        """

    def all_payments(self):
        """Return every payment order.

        Returns:
            list[PaymentRecord]: in claim id order.
        """
