"""PaymentLedger that keeps payments in a dict, for development and tests."""
from threading import Lock

from claims_agent.claims.payment_ledger import AlreadyPaidError


class InMemoryPaymentLedger:
    """At most one payment per claim, even when two requests arrive together."""

    def __init__(self):
        self._payments = {}
        self._lock = Lock()  # the API serves requests on several threads

    def issue(self, record):
        """See PaymentLedger.issue."""
        with self._lock:
            if record.claim_id in self._payments:
                raise AlreadyPaidError(f"{record.claim_id} is already paid")
            self._payments[record.claim_id] = record

    def payment_for(self, claim_id):
        """See PaymentLedger.payment_for."""
        return self._payments.get(claim_id)

    def all_payments(self):
        """See PaymentLedger.all_payments."""
        with self._lock:
            return [self._payments[claim_id] for claim_id in sorted(self._payments)]
