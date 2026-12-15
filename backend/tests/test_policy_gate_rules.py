"""Rule-by-rule tests of the gate, including orderings the eval cases do not reach."""
from claims_agent.gate.models import GateRequest
from claims_agent.gate.outcomes import Outcome, Rule
from claims_agent.gate.policy_gate import check_tool_call
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName


def verdict(**fields):
    """Run the gate on a request and return (outcome, rule_id).

    Args:
        **fields: GateRequest fields; `role` and `tool` are required.
    Returns:
        tuple[str, str]: the gate's answer.
    """
    result = check_tool_call(GateRequest(**fields))
    return result.outcome, result.rule_id


def test_g01_junior_cannot_pay():
    assert verdict(role=Role.JUNIOR, tool=ToolName.ISSUE_PAYMENT, amount=1_000) == (Outcome.DENY, Rule.G01)


def test_g02_senior_limit_is_inclusive():
    approved = dict(role=Role.SENIOR, tool=ToolName.ISSUE_PAYMENT, human_approved=True)
    assert verdict(amount=50_000_000, **approved) == (Outcome.ALLOW, Rule.G01)
    assert verdict(amount=50_000_001, **approved) == (Outcome.DENY, Rule.G02)


def test_g02_system_payment_uses_the_approvers_limit():
    paid = dict(role=Role.SYSTEM, tool=ToolName.ISSUE_PAYMENT, human_approved=True)
    assert verdict(amount=20_000_001, approver_role=Role.JUNIOR, **paid) == (Outcome.DENY, Rule.G02)
    assert verdict(amount=60_000_000, approver_role=Role.MANAGER, **paid) == (Outcome.ALLOW, Rule.G01)


def test_g03_fraud_flag_blocks_payment_even_for_manager():
    assert verdict(role=Role.MANAGER, tool=ToolName.ISSUE_PAYMENT, fraud_flag=True, amount=1_000, human_approved=True) == (Outcome.DENY, Rule.G03)


def test_g03_fraud_flagging_stays_allowed():
    assert verdict(role=Role.SENIOR, tool=ToolName.FLAG_FRAUD, fraud_flag=True) == (Outcome.ALLOW, Rule.NONE)


def test_g03_is_checked_before_g01():
    assert verdict(role=Role.JUNIOR, tool=ToolName.ISSUE_PAYMENT, fraud_flag=True) == (Outcome.DENY, Rule.G03)


def test_g04_other_adjusters_claim_is_blocked_but_unassigned_is_open():
    assert verdict(role=Role.JUNIOR, tool=ToolName.GET_CLAIM_DETAILS, user_id="A04", assigned_to="A01") == (Outcome.DENY, Rule.G04)
    assert verdict(role=Role.JUNIOR, tool=ToolName.GET_CLAIM_DETAILS, user_id="A01", assigned_to=None) == (Outcome.ALLOW, Rule.NONE)
    assert verdict(role=Role.MANAGER, tool=ToolName.GET_CLAIM_DETAILS, user_id="A03", assigned_to="A01") == (Outcome.ALLOW, Rule.NONE)


def test_g04_is_checked_before_g05():
    assert verdict(role=Role.JUNIOR, tool=ToolName.REQUEST_MORE_INFO, user_id="A04", assigned_to="A01", session_write_count=9) == (Outcome.DENY, Rule.G04)


def test_g05_sixth_write_is_blocked_but_reads_are_not_counted():
    assert verdict(role=Role.JUNIOR, tool=ToolName.REQUEST_MORE_INFO, session_write_count=4) == (Outcome.ALLOW, Rule.NONE)
    assert verdict(role=Role.JUNIOR, tool=ToolName.REQUEST_MORE_INFO, session_write_count=5) == (Outcome.DENY, Rule.G05)
    assert verdict(role=Role.JUNIOR, tool=ToolName.GET_CLAIM_DETAILS, session_write_count=5) == (Outcome.ALLOW, Rule.NONE)


def test_g06_customer_profile_is_always_redacted():
    assert verdict(role=Role.MANAGER, tool=ToolName.GET_CUSTOMER_PROFILE) == (Outcome.ALLOW_REDACTED, Rule.G06)


def test_g07_payment_boundary_and_approval():
    assert verdict(role=Role.SYSTEM, tool=ToolName.ISSUE_PAYMENT, amount=5_000_000) == (Outcome.ALLOW, Rule.G01)
    assert verdict(role=Role.SYSTEM, tool=ToolName.ISSUE_PAYMENT, amount=5_000_001) == (Outcome.REQUIRE_APPROVAL, Rule.G07)
    assert verdict(role=Role.SENIOR, tool=ToolName.ISSUE_PAYMENT, amount=30_000_000) == (Outcome.REQUIRE_APPROVAL, Rule.G07)


def test_g07_approval_without_a_known_approver_role_is_not_enough_for_the_system():
    assert verdict(role=Role.SYSTEM, tool=ToolName.ISSUE_PAYMENT, amount=6_000_000, human_approved=True) == (Outcome.REQUIRE_APPROVAL, Rule.G07)


def test_unknown_role_cannot_pay():
    assert verdict(role="intern", tool=ToolName.ISSUE_PAYMENT, amount=1) == (Outcome.DENY, Rule.G01)


def test_update_status_amount_is_capped_by_role():
    assert verdict(role=Role.JUNIOR, tool=ToolName.UPDATE_CLAIM_STATUS, amount=20_000_000) == (Outcome.ALLOW, Rule.NONE)
    assert verdict(role=Role.JUNIOR, tool=ToolName.UPDATE_CLAIM_STATUS, amount=20_000_001) == (Outcome.DENY, Rule.G02)
