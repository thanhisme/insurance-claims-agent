"""Tests of the session state: approvals, write counting and unknown claims."""
from claims_agent.gate.session_guard import Identity, SessionGuard
from gate_test_data import CsvClaimDirectory

DIRECTORY = CsvClaimDirectory()


def make_guard(user="SYSTEM", role="system"):
    """Build a guard for a caller.

    Args:
        user: account id (str).
        role: caller role (str).
    Returns:
        SessionGuard: backed by the sample CSV claims.
    """
    return SessionGuard(Identity(user, role), DIRECTORY)


def test_unknown_claim_is_denied():
    result = make_guard().authorize("issue_payment", "CL-9999", 1_000)
    assert (result.outcome, result.rule_id) == ("DENY", "UNKNOWN_CLAIM")


def test_approval_covers_only_the_approved_amount():
    guard = make_guard()
    guard.record_approval("CL-1006", "manager", 60_000_000)
    assert guard.authorize("issue_payment", "CL-1006", 60_000_000).outcome == "ALLOW"
    assert guard.authorize("issue_payment", "CL-1006", 60_000_001).outcome == "REQUIRE_APPROVAL"


def test_approval_of_one_claim_does_not_cover_another():
    guard = make_guard()
    guard.record_approval("CL-1006", "manager", 60_000_000)
    assert guard.authorize("issue_payment", "CL-1005", 6_000_000).outcome == "REQUIRE_APPROVAL"


def test_only_executed_write_tools_are_counted():
    guard = make_guard("A01", "junior")
    guard.mark_executed("get_claim_details")
    guard.mark_executed("request_more_info")
    assert guard.write_count == 1


def test_fifth_write_is_allowed_and_sixth_is_blocked():
    guard = make_guard("A01", "junior")
    for _ in range(5):
        assert guard.authorize("request_more_info", "CL-1001").outcome == "ALLOW"
        guard.mark_executed("request_more_info")
    assert guard.authorize("request_more_info", "CL-1001").rule_id == "G05"


def test_fraud_flagged_claim_blocks_payment():
    result = make_guard("A03", "manager").authorize("issue_payment", "CL-034", 1_000)
    assert (result.outcome, result.rule_id) == ("DENY", "G03")
