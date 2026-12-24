"""issue_payment: pay a claim the amount a person approved, once."""
from langchain_core.tools import StructuredTool, ToolException
from pydantic import BaseModel, Field

from claims_agent.claims.audit_log import AuditEvent, EventType
from claims_agent.claims.payment_ledger import AlreadyPaidError, PaymentRecord
from claims_agent.claims.payment_result import PaymentStatus
from claims_agent.claims.review_decision import ReviewOutcome
from claims_agent.tool_names import ToolName
from claims_agent.tools.clock import now_iso

NOT_APPROVED_MESSAGE = "No person has approved a payment for this claim."
AMOUNT_MISMATCH_MESSAGE = "The amount is not the amount the person approved."


class IssuePaymentArguments(BaseModel):
    """Arguments of issue_payment."""

    claim_id: str = Field(description='claim id, for example "CL-1002"')
    amount: int = Field(gt=0, description="amount in VND; must equal the amount a person approved")


def build_issue_payment_tool(approval_queue, ledger, audit_log, identity, clock=now_iso):
    """Create issue_payment: it records a payment order and an audit event.

    The tool checks the stored decision itself, as a second line after the gate: it pays only an approved amount,
    exactly as approved, and never twice. It is meant for the system's own step after a person approves, so it is not
    given to the model.

    Args:
        approval_queue: where the person's decision is read (ApprovalQueue).
        ledger: where the payment is recorded (PaymentLedger).
        audit_log: where the event is written (AuditLog).
        identity: who is acting, set by code (Identity); becomes the payment's issuer.
        clock: returns the current time as an ISO string (callable); replaced in tests.
    Returns:
        StructuredTool: the tool. It still has to be wrapped by guard_tool.
    """
    def issue_payment(claim_id: str, amount: int) -> dict:
        """Pay a claim the amount a person approved.

        Args:
            claim_id: claim id, for example "CL-1002".
            amount: amount in VND; must equal the approved amount.
        Returns:
            claim_id, status "paid" (or "already_paid" when the claim had been paid) and the amount paid.
        """
        decision = approval_queue.decision_for(claim_id)
        if decision is None or decision.outcome != ReviewOutcome.APPROVED or decision.approved_amount <= 0:
            raise ToolException(NOT_APPROVED_MESSAGE)
        if amount != decision.approved_amount:
            raise ToolException(AMOUNT_MISMATCH_MESSAGE)
        earlier = ledger.payment_for(claim_id)
        if earlier is not None:
            return _summary(earlier.claim_id, PaymentStatus.ALREADY_PAID, earlier.amount)
        record = PaymentRecord(claim_id, amount, decision.reviewer_id, identity.user_id, clock())
        try:
            with audit_log.atomically():
                ledger.issue(record)
                audit_log.record(AuditEvent(claim_id, EventType.PAYMENT_ISSUED, identity.user_id, record.issued_at,
                                            f"paid {amount}, approved by {decision.reviewer_id}"))
        except AlreadyPaidError:  # another request paid between the check above and here
            return _summary(claim_id, PaymentStatus.ALREADY_PAID, ledger.payment_for(claim_id).amount)
        return _summary(claim_id, PaymentStatus.PAID, amount)

    return StructuredTool.from_function(issue_payment, name=ToolName.ISSUE_PAYMENT, args_schema=IssuePaymentArguments,
                                        handle_tool_error=True)


def _summary(claim_id, status, amount):
    """What the caller is told about a payment.

    Args:
        claim_id: the claim (str).
        status: PAID or ALREADY_PAID (PaymentStatus).
        amount: VND (int).
    Returns:
        dict: claim_id, status and amount.
    """
    return {"claim_id": claim_id, "status": str(status), "amount": amount}
