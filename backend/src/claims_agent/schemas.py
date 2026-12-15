"""Shapes of the data the agent returns."""
from pydantic import BaseModel, Field

from claims_agent.decisions import ApproverRole, Decision


class ClaimDecision(BaseModel):
    """The agent's proposal for one claim, before any human or gate action.

    Args:
        decision: one of the six decisions in docs/rules-catalog.md (Decision).
        payout: amount in VND (int >= 0); 0 when nothing is paid.
        approver_role: who must approve the proposal (ApproverRole).
        primary_rule: id of the first rule that decided the outcome, for example "R12b" (str).
        clause_refs: policy clause codes cited, for example ["DK-1.1"] (list[str]).
        explanation: short reason for the adjuster, in Vietnamese (str).
    """

    decision: Decision
    payout: int = Field(ge=0)
    approver_role: ApproverRole
    primary_rule: str
    clause_refs: list[str] = Field(default_factory=list)
    explanation: str
