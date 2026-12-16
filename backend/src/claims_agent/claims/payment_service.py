"""The system's step after a person approves: pay the approved amount, through the policy gate."""
from claims_agent.claims.payment_result import PaymentResult, PaymentStatus
from claims_agent.claims.review_decision import ReviewOutcome
from claims_agent.gate.session_guard import SessionGuard
from claims_agent.gate.tool_guard import BLOCKED_PREFIX, guard_tool
from claims_agent.identity import SYSTEM_IDENTITY
from claims_agent.run_trace.usage import RunKind, RunUsage
from claims_agent.run_trace.usage_recording import record_usage
from claims_agent.tools.clock import now_iso
from claims_agent.tools.issue_payment import build_issue_payment_tool

NOTHING_TO_PAY_MESSAGE = "There is no approved amount to pay for this claim."


class PaymentService:
    """Pays a claim after a person approved it. Code does this, not the model, so the model cannot pay.

    Args:
        repository: where a claim's assignment and fraud flag are read (ClaimDirectory).
        approval_queue: where the person's decision is read (ApprovalQueue).
        ledger: where payments are recorded (PaymentLedger).
        audit_log: where events are written (AuditLog).
        clock: returns the current time as an ISO string (callable); replaced in tests.
        usage_log: where a payment the gate stopped is counted (UsageLog or None).
    """

    def __init__(self, repository, approval_queue, ledger, audit_log, clock=now_iso, usage_log=None):
        self.repository = repository
        self.approval_queue = approval_queue
        self.ledger = ledger
        self.audit_log = audit_log
        self.clock = clock
        self.usage_log = usage_log

    def pay_approved(self, claim_id):
        """Pay the amount a person approved on a claim, if the gate allows it.

        The amount comes from the stored decision, not from the caller. Calling it again changes nothing.

        Args:
            claim_id: the claim, for example "CL-1002" (str).
        Returns:
            PaymentResult: PAID, ALREADY_PAID, BLOCKED (with the gate's reason in the message) or NOT_PAYABLE.
        """
        decision = self.approval_queue.decision_for(claim_id)
        if decision is None or decision.outcome != ReviewOutcome.APPROVED or decision.approved_amount <= 0:
            return PaymentResult(claim_id, PaymentStatus.NOT_PAYABLE, 0, NOTHING_TO_PAY_MESSAGE)
        guard = SessionGuard(SYSTEM_IDENTITY, self.repository, self.approval_queue)
        tool = guard_tool(build_issue_payment_tool(self.approval_queue, self.ledger, self.audit_log, SYSTEM_IDENTITY, self.clock), guard)
        output = tool.invoke({"claim_id": claim_id, "amount": decision.approved_amount})
        if isinstance(output, dict):
            return PaymentResult(claim_id, PaymentStatus(output["status"]), output["amount"], "")
        status = PaymentStatus.BLOCKED if output.startswith(BLOCKED_PREFIX) else PaymentStatus.NOT_PAYABLE
        if status == PaymentStatus.BLOCKED and self.usage_log is not None:
            record_usage(self.usage_log, RunUsage(self.clock(), RunKind.PAYMENT, claim_id, SYSTEM_IDENTITY.user_id, 0, 0, 0, 0.0, 1))
        return PaymentResult(claim_id, status, 0, output)
