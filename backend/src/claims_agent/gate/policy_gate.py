"""The gate rules G01 to G07 as one pure function, so every outcome can be tested without a model."""
from claims_agent.gate.models import GateRequest, GateResult

AUTO_APPROVE_MAX = 5_000_000  # a payment above this needs a person's approval
ROLE_LIMIT = {"junior": 20_000_000, "senior": 50_000_000, "manager": 10_000_000_000}  # per-payment approval limit in VND
MAX_WRITES_PER_SESSION = 5
WRITE_TOOLS = frozenset({"request_more_info", "submit_for_approval", "update_claim_status", "issue_payment", "flag_fraud"})
CLAIM_SCOPED_TOOLS = frozenset({"get_claim_details", "update_claim_status", "submit_for_approval",
                                "request_more_info", "issue_payment", "flag_fraud"})
PAYERS = ("senior", "manager", "system")


def check_tool_call(request):
    """Judge one tool call. Check order: G04, G05, then for a payment G03, G01, G02, G07.

    Args:
        request: the call to judge (GateRequest).
    Returns:
        GateResult: ALLOW, DENY, REQUIRE_APPROVAL or ALLOW_REDACTED, with the deciding rule id.
    """
    if _outside_assignment(request):
        return GateResult("DENY", "G04")
    if request.tool in WRITE_TOOLS and request.session_write_count >= MAX_WRITES_PER_SESSION:
        return GateResult("DENY", "G05")
    if request.tool == "issue_payment":
        return _check_payment(request)
    if request.tool == "update_claim_status" and request.amount > ROLE_LIMIT.get(request.role, 0):
        return GateResult("DENY", "G02")
    if request.tool == "get_customer_profile":
        return GateResult("ALLOW_REDACTED", "G06")
    return GateResult("ALLOW", "-")


def _outside_assignment(request):
    """G04: a non-manager may only touch claims assigned to them; an unassigned claim is open to all.

    Args:
        request: the call to judge (GateRequest).
    Returns:
        bool: True when the call must be denied.
    """
    return (request.tool in CLAIM_SCOPED_TOOLS and bool(request.assigned_to)
            and request.role not in ("manager", "system") and request.assigned_to != request.user_id)


def _check_payment(request):
    """G03, G01, G02, G07 for issue_payment.

    Args:
        request: the payment call (GateRequest).
    Returns:
        GateResult: the outcome for this payment.
    """
    if request.fraud_flag:
        return GateResult("DENY", "G03")
    if request.role not in PAYERS:
        return GateResult("DENY", "G01")
    if request.role in ROLE_LIMIT and request.amount > ROLE_LIMIT[request.role]:
        return GateResult("DENY", "G02")
    if request.amount > AUTO_APPROVE_MAX:
        # A human caller is their own approver; the system must name who approved.
        approver = request.approver_role if request.approver_role in ROLE_LIMIT else (
            request.role if request.role in ROLE_LIMIT else None)
        if not request.human_approved or approver is None:
            return GateResult("REQUIRE_APPROVAL", "G07")
        if request.amount > ROLE_LIMIT[approver]:
            return GateResult("DENY", "G02")
    return GateResult("ALLOW", "G01")
