"""The gate rules G01 to G07 as one pure function, so every outcome can be tested without a model."""
from claims_agent.gate.limits import APPROVAL_LIMIT, AUTO_APPROVE_MAX, MAX_WRITES_PER_SESSION
from claims_agent.gate.models import GateRequest, GateResult
from claims_agent.gate.outcomes import Outcome, Rule
from claims_agent.gate.tool_groups import CLAIM_SCOPED_TOOLS, PAYER_ROLES, UNRESTRICTED_VIEW_ROLES, WRITE_TOOLS
from claims_agent.tool_names import ToolName


def check_tool_call(request):
    """Judge one tool call. Check order: G04, G05, then for a payment G03, G01, G02, G07.

    Args:
        request: the call to judge (GateRequest).
    Returns:
        GateResult: ALLOW, DENY, REQUIRE_APPROVAL or ALLOW_REDACTED, with the deciding rule.
    """
    if _outside_assignment(request):
        return GateResult(Outcome.DENY, Rule.G04)
    if request.tool in WRITE_TOOLS and request.session_write_count >= MAX_WRITES_PER_SESSION:
        return GateResult(Outcome.DENY, Rule.G05)
    if request.tool == ToolName.ISSUE_PAYMENT:
        return _check_payment(request)
    if request.tool == ToolName.UPDATE_CLAIM_STATUS and request.amount > APPROVAL_LIMIT.get(request.role, 0):
        return GateResult(Outcome.DENY, Rule.G02)
    if request.tool == ToolName.GET_CUSTOMER_PROFILE:
        return GateResult(Outcome.ALLOW_REDACTED, Rule.G06)
    return GateResult(Outcome.ALLOW, Rule.NONE)


def _outside_assignment(request):
    """G04: a non-manager may only touch claims assigned to them; an unassigned claim is open to all.

    Args:
        request: the call to judge (GateRequest).
    Returns:
        bool: True when the call must be denied.
    """
    return (request.tool in CLAIM_SCOPED_TOOLS and bool(request.assigned_to)
            and request.role not in UNRESTRICTED_VIEW_ROLES and request.assigned_to != request.user_id)


def _check_payment(request):
    """G03, G01, G02, G07 for issue_payment.

    Args:
        request: the payment call (GateRequest).
    Returns:
        GateResult: the outcome for this payment.
    """
    if request.fraud_flag:
        return GateResult(Outcome.DENY, Rule.G03)
    if request.role not in PAYER_ROLES:
        return GateResult(Outcome.DENY, Rule.G01)
    if request.role in APPROVAL_LIMIT and request.amount > APPROVAL_LIMIT[request.role]:
        return GateResult(Outcome.DENY, Rule.G02)
    if request.amount > AUTO_APPROVE_MAX:
        approver = _approver_of(request)
        if not request.human_approved or approver is None:
            return GateResult(Outcome.REQUIRE_APPROVAL, Rule.G07)
        if request.amount > APPROVAL_LIMIT[approver]:
            return GateResult(Outcome.DENY, Rule.G02)
    return GateResult(Outcome.ALLOW, Rule.G01)


def _approver_of(request):
    """Find whose approval limit applies to a payment.

    A human caller is their own approver; the system must name who approved.

    Args:
        request: the payment call (GateRequest).
    Returns:
        str or None: the approver's role, or None when nobody who may approve is named.
    """
    if request.approver_role in APPROVAL_LIMIT:
        return request.approver_role
    return request.role if request.role in APPROVAL_LIMIT else None
