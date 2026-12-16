"""The ledger pays a claim at most once."""
from concurrent.futures import ThreadPoolExecutor

import pytest

from claims_agent.claims.in_memory_payment_ledger import InMemoryPaymentLedger
from claims_agent.claims.payment_ledger import AlreadyPaidError, PaymentRecord


def record(claim_id="CL-1002", amount=16_000_000):
    """A payment order.

    Args:
        claim_id: the claim (str).
        amount: VND (int).
    Returns:
        PaymentRecord: issued by SYSTEM after A01's approval.
    """
    return PaymentRecord(claim_id, amount, "A01", "SYSTEM", "2026-12-16T10:00:00")


def test_unpaid_claim_has_no_payment():
    assert InMemoryPaymentLedger().payment_for("CL-1002") is None


def test_issued_payment_can_be_read_back():
    ledger = InMemoryPaymentLedger()
    ledger.issue(record())
    assert ledger.payment_for("CL-1002") == record()


def test_second_payment_for_the_same_claim_is_refused_and_the_first_stays():
    ledger = InMemoryPaymentLedger()
    ledger.issue(record(amount=16_000_000))
    with pytest.raises(AlreadyPaidError):
        ledger.issue(record(amount=99_000_000))
    assert ledger.payment_for("CL-1002").amount == 16_000_000


def test_two_payments_at_once_pay_exactly_one():
    ledger = InMemoryPaymentLedger()

    def try_issue(_):
        """Issue the same claim; True when this attempt was the one that paid."""
        try:
            ledger.issue(record())
            return True
        except AlreadyPaidError:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(try_issue, range(50)))
    assert results.count(True) == 1
