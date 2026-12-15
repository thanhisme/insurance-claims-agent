"""Per-session state the gate needs: who is calling, which payments a person approved, how many writes were made."""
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
    """

    def __init__(self, identity, directory):
        self.identity = identity
        self.directory = directory
        self.write_count = 0
        self._approvals = {}  # claim_id -> (approver role, approved amount); set only by code, never by the model

    def record_approval(self, claim_id, approver_role, approved_amount):
        """Remember that a person approved a payment (call this when the reviewer presses Approve).

        Args:
            claim_id: the claim being paid (str).
            approver_role: role of the person who approved (Role: JUNIOR, SENIOR or MANAGER).
            approved_amount: the amount the person approved, after any Modify (int >= 0).
        """
        self._approvals[claim_id] = (approver_role, approved_amount)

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
        approver_role, approved_amount = self._approvals.get(claim_id, (None, 0))
        request = GateRequest(
            role=self.identity.role, tool=tool, user_id=self.identity.user_id,
            assigned_to=scope.assigned_to, fraud_flag=scope.fraud_flag, amount=amount,
            # an approval covers only the amount the person saw; paying more needs a new approval
            human_approved=approver_role is not None and amount <= approved_amount,
            approver_role=approver_role, session_write_count=self.write_count)
        return check_tool_call(request)

    def mark_executed(self, tool):
        """Count a write tool that actually ran, for the per-session write limit.

        Args:
            tool: tool name (str).
        """
        if tool in WRITE_TOOLS:
            self.write_count += 1
