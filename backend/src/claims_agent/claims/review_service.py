"""Approve, reject or modify the agent's proposals. This is done by a person through the interface, never by the model."""
from claims_agent.claims.audit_log import AuditEvent, EventType
from claims_agent.claims.review_decision import ReviewDecision, ReviewOutcome
from claims_agent.claims.review_errors import ReviewError, ReviewErrorCode
from claims_agent.decisions import ApprovalDecision
from claims_agent.gate.limits import APPROVAL_LIMIT
from claims_agent.gate.view_rule import may_view_claim
from claims_agent.roles import REVIEWER_RANK, Role
from claims_agent.tools.clock import now_iso


def may_reject_flagged(reviewer):
    """Tell whether a person may turn down a claim under fraud check (convention D24: the manager).

    Args:
        reviewer: the signed-in person (Identity).
    Returns:
        bool: True for a manager.
    """
    return REVIEWER_RANK.get(reviewer.role, 0) >= REVIEWER_RANK[Role.MANAGER]


class ReviewService:
    """The reviewer side of the approval queue.

    Args:
        queue: where proposals wait and decisions are kept (ApprovalQueue).
        audit_log: where each decision is recorded (AuditLog).
        directory: where a claim's assignment is read (ClaimDirectory).
        clock: returns the current time as an ISO string (callable); replaced in tests.
    """

    def __init__(self, queue, audit_log, directory, clock=now_iso):
        self.queue = queue
        self.audit_log = audit_log
        self.directory = directory
        self.clock = clock

    def list_pending(self, reviewer):
        """List the proposals this person may decide.

        Args:
            reviewer: the signed-in person (Identity).
        Returns:
            list[ApprovalRequest]: waiting proposals whose approver role the person meets, on claims they may see.
        """
        return [request for request in self.queue.all_pending()
                if self._may_decide(reviewer, request.claim_id, request.approver_role)]

    def approve(self, claim_id, reviewer, amount=None):
        """Approve the waiting proposal, optionally with a different amount (Modify).

        Args:
            claim_id: for example "CL-1002" (str).
            reviewer: the signed-in person (Identity).
            amount: the amount in VND to approve (int >= 0), or None to approve the proposed amount.
        Returns:
            ReviewDecision: the decision that was recorded.
        Raises:
            ReviewError: if nothing is waiting, the person may not decide it, the amount is invalid or above their limit.
        """
        request = self._waiting_request(claim_id, reviewer)
        proposed = request.payout
        approved = proposed if amount is None else amount
        if approved < 0 or (request.decision == ApprovalDecision.DENY and approved != 0):
            raise ReviewError(ReviewErrorCode.INVALID_AMOUNT, "The amount is not valid for this proposal.")
        if approved > APPROVAL_LIMIT[reviewer.role]:
            raise ReviewError(ReviewErrorCode.OVER_LIMIT, "The amount is above your approval limit; ask a higher role.")
        return self._record(request, reviewer, ReviewOutcome.APPROVED, approved, "")

    def reject(self, claim_id, reviewer, reason):
        """Reject the waiting proposal.

        Args:
            claim_id: for example "CL-1002" (str).
            reviewer: the signed-in person (Identity).
            reason: why, shown later in the audit trail (str, not blank).
        Returns:
            ReviewDecision: the decision that was recorded; no amount is approved.
        Raises:
            ReviewError: if nothing is waiting, the person may not decide it, or the reason is blank.
        """
        request = self._waiting_request(claim_id, reviewer)
        if not reason.strip():
            raise ReviewError(ReviewErrorCode.REASON_REQUIRED, "A rejection needs a reason.")
        return self._record(request, reviewer, ReviewOutcome.REJECTED, 0, reason.strip())

    def reject_flagged(self, claim_id, reviewer, reason):
        """Close a claim under fraud check that has no proposal. Nothing is paid, and the flag stays.

        Args:
            claim_id: for example "CL-1002"; the caller has checked it is under fraud check (str).
            reviewer: the signed-in person (Identity).
            reason: why, shown later in the audit trail (str, not blank).
        Returns:
            ReviewDecision: the decision that was recorded.
        Raises:
            ReviewError: NOT_PERMITTED, ROLE_TOO_LOW, REASON_REQUIRED or NOT_UNDER_FRAUD_CHECK.
        """
        if not self._may_see(reviewer, claim_id):
            raise ReviewError(ReviewErrorCode.NOT_PERMITTED, "This claim is assigned to someone else.")
        if not may_reject_flagged(reviewer):
            raise ReviewError(ReviewErrorCode.ROLE_TOO_LOW, "Only a manager can reject a claim under fraud check.")
        if not reason.strip():
            raise ReviewError(ReviewErrorCode.REASON_REQUIRED, "A rejection needs a reason.")
        if not self.directory.get_scope(claim_id).fraud_flag:
            raise ReviewError(ReviewErrorCode.NOT_UNDER_FRAUD_CHECK, "This claim is not under fraud check.")
        decision = ReviewDecision(claim_id, ReviewOutcome.FRAUD_REJECTED, reviewer.user_id, reviewer.role, 0, 0,
                                  reason.strip(), self.clock())
        try:
            with self.audit_log.atomically():
                self.queue.decide_without_proposal(claim_id, decision)
                self.audit_log.record(AuditEvent(claim_id, EventType.HUMAN_DECISION, reviewer.user_id, decision.decided_at,
                                                 f"{decision.outcome} 0 - {decision.reason}"))
        except ValueError:
            raise ReviewError(ReviewErrorCode.NOT_UNDER_FRAUD_CHECK, "This claim was already decided.") from None
        return decision

    def _waiting_request(self, claim_id, reviewer):
        """Find the proposal and check the person may decide it.

        Args:
            claim_id: for example "CL-1002" (str).
            reviewer: the signed-in person (Identity).
        Returns:
            ApprovalRequest: the waiting proposal.
        Raises:
            ReviewError: NO_PENDING_PROPOSAL, NOT_PERMITTED or ROLE_TOO_LOW.
        """
        request = self.queue.pending_for(claim_id)
        if request is None:
            raise ReviewError(ReviewErrorCode.NO_PENDING_PROPOSAL, "No proposal is waiting on this claim.")
        if not self._may_see(reviewer, claim_id):
            raise ReviewError(ReviewErrorCode.NOT_PERMITTED, "This claim is assigned to someone else.")
        if not self._role_is_enough(reviewer, request.approver_role):
            raise ReviewError(ReviewErrorCode.ROLE_TOO_LOW, "This proposal needs a higher role than yours.")
        return request

    def _may_decide(self, reviewer, claim_id, approver_role):
        """True when the person can see the claim and their role meets the proposal's approver role."""
        return self._may_see(reviewer, claim_id) and self._role_is_enough(reviewer, approver_role)

    def _may_see(self, reviewer, claim_id):
        """Apply the assignment rule G04 to a person looking at a claim."""
        return may_view_claim(reviewer, self.directory.get_scope(claim_id).assigned_to)

    @staticmethod
    def _role_is_enough(reviewer, approver_role):
        """True when the person's role ranks at least as high as the role the proposal needs."""
        return REVIEWER_RANK.get(reviewer.role, 0) >= REVIEWER_RANK[approver_role]

    def _record(self, request, reviewer, outcome, amount, reason):
        """Store the decision, take the proposal off the queue and write the audit event, all or nothing.

        Args:
            request: the proposal being decided (ApprovalRequest).
            reviewer: the signed-in person (Identity).
            outcome: approved or rejected (ReviewOutcome).
            amount: the approved amount in VND (int >= 0).
            reason: the reason text (str).
        Returns:
            ReviewDecision: what was stored.
        """
        decision = ReviewDecision(request.claim_id, outcome, reviewer.user_id, reviewer.role, amount, request.payout,
                                  reason, self.clock())
        detail = f"{outcome} {amount}" + (f" (proposed {request.payout})" if decision.modified else "") + (f" - {reason}" if reason else "")
        try:
            with self.audit_log.atomically():
                self.queue.resolve(request.claim_id, decision)
                self.audit_log.record(AuditEvent(request.claim_id, EventType.HUMAN_DECISION, reviewer.user_id, decision.decided_at, detail))
        except KeyError:  # another person decided between our check and this write
            raise ReviewError(ReviewErrorCode.NO_PENDING_PROPOSAL, "No proposal is waiting on this claim.") from None
        return decision
