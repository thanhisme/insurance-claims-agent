"""Per-session state the gate needs: who is calling, what a person approved, how many writes were made."""
from claims_agent.claims.review_decision import ReviewOutcome
from claims_agent.gate.claim_directory import ClaimScope
from claims_agent.gate.models import GateRequest, GateResult
from claims_agent.gate.outcomes import Outcome, Rule
from claims_agent.gate.policy_gate import check_tool_call
from claims_agent.gate.tool_groups import WRITE_TOOLS


class SessionGuard:
    """Builds gate requests from trusted state and counts the writes of one working session.

    Args:
        identity: the caller (claims_agent.identity.Identity).
        directory: lookup of claim scope (ClaimDirectory).
        approvals: where a person's stored decisions are read, anything with `decision_for(claim_id)` such as an
            ApprovalQueue; None means nobody has approved anything.
    """

    def __init__(self, identity, directory, approvals=None):
        self.identity = identity
        self.directory = directory
        self.approvals = approvals
        self.write_count = 0

    def authorize(self, tool, claim_id=None, amount=0):
        """Ask the gate whether the next tool call may run.

        Args:
            tool: tool name (str).
            claim_id: claim the call is about, None for tools without a claim (str or None).
            amount: amount in VND the call would move or set (int >= 0).
        Returns:
            GateResult: the gate's answer; DENY with rule UNKNOWN_CLAIM when the claim id does not exist.
        """
        scope = ClaimScope(assigned_to=None, fraud_flag=False)
        if claim_id:
            try:
                scope = self.directory.get_scope(claim_id)
            except KeyError:
                return GateResult(Outcome.DENY, Rule.UNKNOWN_CLAIM)
        approver_role, approved_amount = self._stored_approval(claim_id)
        request = GateRequest(
            role=self.identity.role, tool=tool, user_id=self.identity.user_id,
            assigned_to=scope.assigned_to, fraud_flag=scope.fraud_flag, amount=amount,
            # an approval covers only the amount the person saw; paying more needs a new approval
            human_approved=approver_role is not None and amount <= approved_amount,
            approver_role=approver_role, session_write_count=self.write_count)
        return check_tool_call(request)

    def _stored_approval(self, claim_id):
        """Read the person's stored approval for a claim.

        Args:
            claim_id: the claim (str or None).
        Returns:
            tuple: (role of the approver, approved amount in VND); (None, 0) when the claim has no approval,
            or the person rejected it.
        """
        decision = self.approvals.decision_for(claim_id) if self.approvals and claim_id else None
        if decision is None or decision.outcome != ReviewOutcome.APPROVED:
            return None, 0
        return decision.reviewer_role, decision.approved_amount

    def mark_executed(self, tool):
        """Count a write tool that actually ran, for the per-session write limit.

        Args:
            tool: tool name (str).
        """
        if tool in WRITE_TOOLS:
            self.write_count += 1
