"""Who must approve a proposal, worked out in code from the decision and the amount."""
from claims_agent.decisions import ApprovalDecision, ApproverRole
from claims_agent.gate.limits import APPROVAL_LIMIT
from claims_agent.roles import Role


def required_approver(decision, payout):
    """Pick the lowest role allowed to approve this proposal.

    Args:
        decision: what the agent proposes (ApprovalDecision).
        payout: amount in VND the proposal would pay (int >= 0).
    Returns:
        ApproverRole: MANAGER for NEEDS_MANAGER; for NEEDS_ADJUSTER JUNIOR up to the junior limit and SENIOR above it;
        JUNIOR for DENY.
    """
    if decision == ApprovalDecision.NEEDS_MANAGER:
        return ApproverRole.MANAGER
    if decision == ApprovalDecision.NEEDS_ADJUSTER and payout > APPROVAL_LIMIT[Role.JUNIOR]:
        return ApproverRole.SENIOR
    return ApproverRole.JUNIOR
