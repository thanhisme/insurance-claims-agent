"""auto_approve_claim: approve and pay a small, clean claim without waiting for a person."""
from langchain_core.tools import StructuredTool, ToolException
from pydantic import BaseModel, Field

from claims_agent.claims.approval_queue import ApprovalRequest
from claims_agent.claims.audit_log import AuditEvent, EventType
from claims_agent.claims.fraud_signals import FraudRouting, assess_fraud
from claims_agent.claims.proposal_citations import clauses_for_proposal
from claims_agent.claims.review_decision import ReviewDecision, ReviewOutcome
from claims_agent.decisions import ApprovalDecision, ApproverRole, Decision
from claims_agent.gate.limits import AUTO_APPROVE_MAX
from claims_agent.identity import SYSTEM_IDENTITY
from claims_agent.tool_names import ToolName
from claims_agent.tools.clock import now_iso
from claims_agent.tools.proposal_basis import proposal_basis

AUTO_APPROVE_RULE = "R12a"  # the routing rule for a payout at or below the auto-approve limit
GRACE_RULE = "R01e"  # a claim in the grace days is covered; the rule's clause is cited
CLAIM_NOT_FOUND_MESSAGE = "No claim with this id exists. Check the id and try again."
ALREADY_DECIDED_MESSAGE = "This claim already has a decision or a waiting proposal; nothing was approved."
NOT_ELIGIBLE_MESSAGE = "This claim cannot be approved automatically ({reasons}). Send it with submit_for_approval instead, choosing the decision from the payout."
REASON_TOTAL_LOSS = "total loss"
REASON_OVER_LIMIT = f"payout above {AUTO_APPROVE_MAX:,} VND"
REASON_FRAUD_SIGNAL = "a fraud signal is present"
REASON_FLAGGED_TEXT = "the customer's description was flagged"
REASON_FRAUD_FLAG = "the claim is flagged as fraud"
AUTO_APPROVED_STATUS = "auto_approved"


class AutoApproveClaimArguments(BaseModel):
    """Arguments of auto_approve_claim. The amount is not an argument: code works it out."""

    claim_id: str = Field(description='claim id, for example "CL-1009"')
    story_contradicts_incident_type: bool = Field(default=False, description="true only when the description clearly does not fit the incident type (fraud signal F4)")
    explanation: str = Field(min_length=1, description="short reason for the record")


def build_auto_approve_claim_tool(repository, queue, audit_log, identity, policy, validity_checker, pay_approved, scanner=None, clock=now_iso, evidence=None):
    """Create auto_approve_claim: it approves a claim that passes every check and has the system pay it.

    Code decides whether the claim may be approved this way, never the model: the claim must pass the validity rules, show no
    fraud signal (the model's F4 judgment counts), have a text that was not flagged, not be flagged as fraud, and its computed
    payout must be above zero, not a total loss, and at most the auto-approve limit. The amount is the computed payout. The
    payment is made by the system through the gate, as after a person's approval.

    Args:
        repository: source of claim facts, payout inputs and the fraud flag (ClaimRepository that is also a ClaimDirectory).
        queue: where the automatic decision is kept (ApprovalQueue).
        audit_log: where the event is written (AuditLog).
        identity: who is acting, set by code (Identity); becomes the proposal's submitter.
        policy: the clauses and rule links (PolicyClauses).
        validity_checker: applies the validity rules (ValidityChecker).
        pay_approved: pays the approved amount of a claim through the gate (callable taking a claim id, returning PaymentResult).
        scanner: finds instructions and data requests in the customer's description (GuardrailScanner or None).
        clock: returns the current time as an ISO string (callable); replaced in tests.
        evidence: where the approval's cited clauses are noted for this run (RunEvidence or None).
    Returns:
        StructuredTool: the tool. It still has to be wrapped by guard_tool.
    """
    def auto_approve_claim(claim_id: str, explanation: str, story_contradicts_incident_type: bool = False) -> dict:
        """Approve a small, clean claim and have the system pay it, with no person in between. Use it when check_claim_validity says VALID,
        check_fraud_signals shows no signal, and the payout is at most 5,000,000 VND. If the claim does not qualify the tool says why and
        nothing is paid; then send it with submit_for_approval.

        Args:
            claim_id: claim id, for example "CL-1009".
            explanation: short reason for the record.
            story_contradicts_incident_type: true only when the description clearly does not fit the incident type.
        Returns:
            claim_id, status "auto_approved", payout (VND, set by the system), primary_rule, clause_refs and payment (paid, blocked, ...).
        """
        try:
            if queue.pending_for(claim_id) is not None or queue.decision_for(claim_id) is not None:
                raise ToolException(ALREADY_DECIDED_MESSAGE)
            basis = proposal_basis(repository, claim_id, ApprovalDecision.NEEDS_ADJUSTER, validity_checker)
            facts = repository.get_claim_facts(claim_id)
            description = repository.get_claim(claim_id).get("description", "")
            assessment = assess_fraud(repository.get_fraud_facts(claim_id), story_contradicts_incident_type)
            fraud_flagged = repository.get_scope(claim_id).fraud_flag
        except KeyError as error:
            raise ToolException(CLAIM_NOT_FOUND_MESSAGE) from error
        result = basis.payout_result
        reasons = [reason for reason, applies in (
            (REASON_TOTAL_LOSS, result.total_loss), (REASON_OVER_LIMIT, result.payout > AUTO_APPROVE_MAX),
            (REASON_FRAUD_SIGNAL, assessment.routing != FraudRouting.NONE),
            (REASON_FLAGGED_TEXT, bool(scanner and scanner.scan(description))), (REASON_FRAUD_FLAG, fraud_flagged)) if applies]
        if reasons:
            raise ToolException(NOT_ELIGIBLE_MESSAGE.format(reasons=", ".join(reasons)))
        grace = validity_checker.check(facts).grace_period
        try:
            cited = clauses_for_proposal(policy, Decision.APPROVE_AUTO, AUTO_APPROVE_RULE, result, (), (GRACE_RULE,) if grace else ())
        except ValueError as error:
            raise ToolException(str(error)) from error
        now = clock()
        try:
            with audit_log.atomically():
                queue.submit(ApprovalRequest(claim_id, str(Decision.APPROVE_AUTO), result.payout, str(ApproverRole.NONE), AUTO_APPROVE_RULE,
                                             cited, explanation, identity.user_id, now))
                queue.resolve(claim_id, ReviewDecision(claim_id, ReviewOutcome.APPROVED, SYSTEM_IDENTITY.user_id, SYSTEM_IDENTITY.role,
                                                       result.payout, result.payout, f"automatic: {explanation}", now))
                audit_log.record(AuditEvent(claim_id, EventType.AUTO_APPROVED, SYSTEM_IDENTITY.user_id, now,
                                            f"approved {result.payout} by {AUTO_APPROVE_RULE}, requested by {identity.user_id}"))
        except ValueError as error:  # another run submitted between our check and this write
            raise ToolException(ALREADY_DECIDED_MESSAGE) from error
        if evidence is not None:
            evidence.add_cited(cited, by_system=cited)
        payment = pay_approved(claim_id)
        return {"claim_id": claim_id, "status": AUTO_APPROVED_STATUS, "payout": result.payout, "primary_rule": AUTO_APPROVE_RULE,
                "clause_refs": list(cited), "payment": str(payment.status)}

    return StructuredTool.from_function(auto_approve_claim, name=ToolName.AUTO_APPROVE_CLAIM, args_schema=AutoApproveClaimArguments,
                                        handle_tool_error=True)
