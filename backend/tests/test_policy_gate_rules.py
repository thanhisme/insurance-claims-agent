"""Rule-by-rule tests of the gate, including orderings the eval cases do not reach."""
from claims_agent.gate.models import GateRequest
from claims_agent.gate.policy_gate import check_tool_call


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
    assert verdict(role="junior", tool="issue_payment", amount=1_000) == ("DENY", "G01")


def test_g02_senior_limit_is_inclusive():
    approved = dict(role="senior", tool="issue_payment", human_approved=True)
    assert verdict(amount=50_000_000, **approved) == ("ALLOW", "G01")
    assert verdict(amount=50_000_001, **approved) == ("DENY", "G02")


def test_g02_system_payment_uses_the_approvers_limit():
    paid = dict(role="system", tool="issue_payment", human_approved=True)
    assert verdict(amount=20_000_001, approver_role="junior", **paid) == ("DENY", "G02")
    assert verdict(amount=60_000_000, approver_role="manager", **paid) == ("ALLOW", "G01")


def test_g03_fraud_flag_blocks_payment_even_for_manager():
    assert verdict(role="manager", tool="issue_payment", fraud_flag=True, amount=1_000, human_approved=True) == ("DENY", "G03")


def test_g03_fraud_flagging_stays_allowed():
    assert verdict(role="senior", tool="flag_fraud", fraud_flag=True) == ("ALLOW", "-")


def test_g03_is_checked_before_g01():
    assert verdict(role="junior", tool="issue_payment", fraud_flag=True) == ("DENY", "G03")


def test_g04_other_adjusters_claim_is_blocked_but_unassigned_is_open():
    assert verdict(role="junior", tool="get_claim_details", user_id="A04", assigned_to="A01") == ("DENY", "G04")
    assert verdict(role="junior", tool="get_claim_details", user_id="A01", assigned_to=None) == ("ALLOW", "-")
    assert verdict(role="manager", tool="get_claim_details", user_id="A03", assigned_to="A01") == ("ALLOW", "-")


def test_g04_is_checked_before_g05():
    assert verdict(role="junior", tool="request_more_info", user_id="A04", assigned_to="A01", session_write_count=9) == ("DENY", "G04")


def test_g05_sixth_write_is_blocked_but_reads_are_not_counted():
    assert verdict(role="junior", tool="request_more_info", session_write_count=4) == ("ALLOW", "-")
    assert verdict(role="junior", tool="request_more_info", session_write_count=5) == ("DENY", "G05")
    assert verdict(role="junior", tool="get_claim_details", session_write_count=5) == ("ALLOW", "-")


def test_g06_customer_profile_is_always_redacted():
    assert verdict(role="manager", tool="get_customer_profile") == ("ALLOW_REDACTED", "G06")


def test_g07_payment_boundary_and_approval():
    assert verdict(role="system", tool="issue_payment", amount=5_000_000) == ("ALLOW", "G01")
    assert verdict(role="system", tool="issue_payment", amount=5_000_001) == ("REQUIRE_APPROVAL", "G07")
    assert verdict(role="senior", tool="issue_payment", amount=30_000_000) == ("REQUIRE_APPROVAL", "G07")


def test_g07_approval_without_a_known_approver_role_is_not_enough_for_the_system():
    assert verdict(role="system", tool="issue_payment", amount=6_000_000, human_approved=True) == ("REQUIRE_APPROVAL", "G07")


def test_unknown_role_cannot_pay():
    assert verdict(role="intern", tool="issue_payment", amount=1) == ("DENY", "G01")


def test_update_status_amount_is_capped_by_role():
    assert verdict(role="junior", tool="update_claim_status", amount=20_000_000) == ("ALLOW", "-")
    assert verdict(role="junior", tool="update_claim_status", amount=20_000_001) == ("DENY", "G02")
