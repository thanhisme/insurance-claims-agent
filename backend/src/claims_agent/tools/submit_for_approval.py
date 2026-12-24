"""submit_for_approval: put the agent's proposal in front of a person."""
from langchain_core.tools import StructuredTool, ToolException
from pydantic import BaseModel, Field

from claims_agent.claims.approval_queue import ApprovalRequest
from claims_agent.claims.approval_routing import required_approver
from claims_agent.claims.audit_log import AuditEvent, EventType
from claims_agent.claims.proposal_citations import clauses_for_proposal
from claims_agent.decisions import ApprovalDecision
from claims_agent.memory.adjustment_suggestion import adjustment_suggestion, suggestion_sentence
from claims_agent.gate.limits import APPROVAL_LIMIT
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName
from claims_agent.tools.clock import now_iso
from claims_agent.tools.proposal_basis import proposal_basis

SUBMITTED_STATUS = "submitted"
ALREADY_PENDING_STATUS = "already_pending"
CLAIM_NOT_FOUND_MESSAGE = "No claim with this id exists. Check the id and try again."
TOO_BIG_FOR_ADJUSTER_MESSAGE = "This payout needs a manager (total loss or above the senior limit). Submit it as NEEDS_MANAGER."


class SubmitForApprovalArguments(BaseModel):
    """Arguments of submit_for_approval. The amount and the approver are not arguments: code works them out."""

    claim_id: str = Field(description='claim id, for example "CL-1002"')
    decision: ApprovalDecision = Field(description="NEEDS_ADJUSTER, NEEDS_MANAGER or DENY (a proposal to reject the claim)")
    primary_rule: str = Field(min_length=1, description='the rule that decided the outcome, for example "R12b"')
    clause_refs: list[str] = Field(default_factory=list, description='extra policy clauses that support the decision, found with search_policy, for example ["DK-1.1"]')
    explanation: str = Field(min_length=1, description="short reason for the person who will decide")


def build_submit_for_approval_tool(repository, queue, audit_log, identity, policy, habit_memory=None, scanner=None, clock=now_iso,
                                   validity_checker=None, evidence=None):
    """Create submit_for_approval: it queues a proposal and records an audit event.

    The payout is computed from the claim's data and the approver role is derived from it, so the model cannot
    put its own amount or approver on a proposal. The cited clauses are completed by code and checked against the policy.
    Nothing is paid and nothing is sent to the customer.

    Args:
        repository: source of the claim's payout inputs (ClaimRepository).
        queue: where the proposal waits (ApprovalQueue).
        audit_log: where the event is written (AuditLog).
        identity: who is acting, set by code (Identity); becomes the proposal's submitter.
        policy: the clauses and rule links, used to complete and check the cited clauses (PolicyClauses).
        habit_memory: reviewer habits (HabitMemory or None). When one applies, the proposal's explanation gets a line with
            the suggestion; the amount is not changed.
        scanner: finds instructions and data requests in the customer's description (GuardrailScanner or None). When it finds
            something, the proposal's explanation says so and an audit event is written; the decision is not changed.
        clock: returns the current time as an ISO string (callable); replaced in tests.
        validity_checker: applies the rules that reject a claim (ValidityChecker or None). When given, a DENY must rest on a violated rule
            or a payout of zero, a claim that a rule rejects cannot be sent as an approval, and the rule that rejects becomes the
            proposal's main rule with the clauses of every violated rule.
        evidence: where the proposal's cited clauses are noted for this run (RunEvidence or None).
    Returns:
        StructuredTool: the tool. It still has to be wrapped by guard_tool.
    """
    def submit_for_approval(claim_id: str, decision: ApprovalDecision, primary_rule: str,
                            explanation: str, clause_refs: list[str] = ()) -> dict:
        """Send your proposal for a claim to the person who must approve it. Nothing is paid by this call.

        Args:
            claim_id: claim id, for example "CL-1002".
            decision: NEEDS_ADJUSTER, NEEDS_MANAGER or DENY (a proposal to reject the claim).
            primary_rule: the rule that decided the outcome, for example "R12b".
            explanation: short reason for the person who will decide.
            clause_refs: policy clauses that support your reasoning beyond the obvious ones, for example ["DK-1.1"]; the system
                adds the clauses of the rules that fired and refuses an id that is not a clause.
        Returns:
            claim_id, status "submitted" (or "already_pending" when a proposal is already waiting), decision, payout
            and approver_role. The payout and approver are set by the system, not by you.
        """
        waiting = queue.pending_for(claim_id)
        if waiting:
            _note_cited(evidence, waiting.clause_refs)
            return _summary(waiting, ALREADY_PENDING_STATUS)
        try:
            basis = proposal_basis(repository, claim_id, decision, validity_checker)
        except KeyError as error:
            raise ToolException(CLAIM_NOT_FOUND_MESSAGE) from error
        result, primary_rule = basis.payout_result, basis.primary_rule or primary_rule
        if decision == ApprovalDecision.NEEDS_ADJUSTER and (result.total_loss or result.payout > APPROVAL_LIMIT[Role.SENIOR]):
            raise ToolException(TOO_BIG_FOR_ADJUSTER_MESSAGE)
        try:
            cited = clauses_for_proposal(policy, decision, primary_rule, result, clause_refs, basis.other_rules)
            from_rules = clauses_for_proposal(policy, decision, primary_rule, result, (), basis.other_rules)
        except ValueError as error:
            raise ToolException(str(error)) from error
        payout = 0 if decision == ApprovalDecision.DENY else result.payout
        if basis.fraud_signals:
            explanation = f"{explanation} Fraud signal {', '.join(str(s) for s in basis.fraud_signals)}: a person must check it before anything is paid."
        flags = scanner.scan(repository.get_claim(claim_id).get("description", "")) if scanner else ()
        if flags:
            explanation = f"{explanation} Guardrail: the customer's description was flagged ({', '.join(str(f) for f in flags)}) and treated as data; a person must check it."
        if habit_memory is not None and decision != ApprovalDecision.DENY:
            suggestion = adjustment_suggestion(habit_memory, repository, claim_id)
            if suggestion:
                explanation = f"{explanation} {suggestion_sentence(suggestion)}"
        request = ApprovalRequest(claim_id, str(decision), payout, str(required_approver(decision, payout)), primary_rule,
                                  cited, explanation, identity.user_id, clock())
        try:
            with audit_log.atomically():
                queue.submit(request)
                audit_log.record(AuditEvent(claim_id, EventType.SUBMITTED_FOR_APPROVAL, identity.user_id, request.submitted_at,
                                            f"{request.decision} {request.payout}, approver {request.approver_role}: {primary_rule}"))
                if flags:
                    audit_log.record(AuditEvent(claim_id, EventType.GUARDRAIL_FLAGGED, identity.user_id, request.submitted_at,
                                                f"{', '.join(str(f) for f in flags)}: the description was treated as data"))
        except ValueError:  # another run submitted between our check and this write
            waiting = queue.pending_for(claim_id)
            if waiting is None:
                raise
            return _summary(waiting, ALREADY_PENDING_STATUS)
        _note_cited(evidence, cited, from_rules)
        return _summary(request, SUBMITTED_STATUS)

    return StructuredTool.from_function(submit_for_approval, name=ToolName.SUBMIT_FOR_APPROVAL,
                                        args_schema=SubmitForApprovalArguments, handle_tool_error=True)


def _note_cited(evidence, clause_ids, by_system=()):
    """Note a proposal's clauses when this run keeps evidence.

    Args:
        evidence: the run's collector (RunEvidence or None).
        clause_ids: the cited ids (iterable[str]).
        by_system: those of them that code added from the rules it applied (iterable[str]).
    Returns:
        None
    """
    if evidence is not None:
        evidence.add_cited(clause_ids, by_system)


def _summary(request, status):
    """What the model is told about a proposal.

    Args:
        request: the proposal (ApprovalRequest).
        status: SUBMITTED_STATUS or ALREADY_PENDING_STATUS (str).
    Returns:
        dict: claim_id, status, decision, payout and approver_role.
    """
    return {"claim_id": request.claim_id, "status": status, "decision": request.decision,
            "payout": request.payout, "approver_role": request.approver_role}
