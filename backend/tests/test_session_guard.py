"""Tests of the session state: approvals, write counting and unknown claims."""
from claims_agent.gate.session_guard import SessionGuard
from claims_agent.identity import Identity
from claims_agent.tool_names import ToolName
from claims_agent.gate.outcomes import Outcome, Rule
from claims_agent.roles import Role
from gate_test_data import CsvClaimDirectory

DIRECTORY = CsvClaimDirectory()


def make_guard(user="SYSTEM", role=Role.SYSTEM):
    """Build a guard for a caller.

    Args:
        user: account id (str).
        role: caller role (str).
    Returns:
        SessionGuard: backed by the sample CSV claims.
    """
    return SessionGuard(Identity(user, role), DIRECTORY)


def test_unknown_claim_is_denied():
    result = make_guard().authorize(ToolName.ISSUE_PAYMENT, "CL-9999", 1_000)
    assert (result.outcome, result.rule_id) == (Outcome.DENY, Rule.UNKNOWN_CLAIM)


def test_approval_covers_only_the_approved_amount():
    guard = make_guard()
    guard.record_approval("CL-1006", Role.MANAGER, 60_000_000)
    assert guard.authorize(ToolName.ISSUE_PAYMENT, "CL-1006", 60_000_000).outcome == Outcome.ALLOW
    assert guard.authorize(ToolName.ISSUE_PAYMENT, "CL-1006", 60_000_001).outcome == Outcome.REQUIRE_APPROVAL


def test_approval_of_one_claim_does_not_cover_another():
    guard = make_guard()
    guard.record_approval("CL-1006", Role.MANAGER, 60_000_000)
    assert guard.authorize(ToolName.ISSUE_PAYMENT, "CL-1005", 6_000_000).outcome == Outcome.REQUIRE_APPROVAL


def test_only_executed_write_tools_are_counted():
    guard = make_guard("A01", Role.JUNIOR)
    guard.mark_executed(ToolName.GET_CLAIM_DETAILS)
    guard.mark_executed(ToolName.REQUEST_MORE_INFO)
    assert guard.write_count == 1


def test_fifth_write_is_allowed_and_sixth_is_blocked():
    guard = make_guard("A01", Role.JUNIOR)
    for _ in range(5):
        assert guard.authorize(ToolName.REQUEST_MORE_INFO, "CL-1001").outcome == Outcome.ALLOW
        guard.mark_executed(ToolName.REQUEST_MORE_INFO)
    assert guard.authorize(ToolName.REQUEST_MORE_INFO, "CL-1001").rule_id == Rule.G05


def test_fraud_flagged_claim_blocks_payment():
    result = make_guard("A03", Role.MANAGER).authorize(ToolName.ISSUE_PAYMENT, "CL-034", 1_000)
    assert (result.outcome, result.rule_id) == (Outcome.DENY, Rule.G03)
