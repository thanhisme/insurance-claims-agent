"""Plain data passed to and returned by the policy gate."""
from dataclasses import dataclass
from typing import Optional

from claims_agent.gate.outcomes import Outcome, Rule


@dataclass(frozen=True)
class GateRequest:
    """Everything the gate needs to judge one tool call. All of it is set by code, never by the model.

    Args:
        role: who calls the tool (Role; an unknown role is allowed and simply gets no permissions).
        tool: name of the tool about to run (ToolName).
        user_id: id of the caller, for example "A01" (str or None).
        assigned_to: adjuster the claim is assigned to; None or "" when unassigned (str or None).
        fraud_flag: the claim is already flagged as fraud (bool).
        amount: amount of the order in VND (int >= 0).
        human_approved: a person has approved this payment (bool).
        approver_role: role of that person when the system executes the payment (Role or None).
        session_write_count: write-tool calls already allowed in this session (int >= 0).
    """

    role: str
    tool: str
    user_id: Optional[str] = None
    assigned_to: Optional[str] = None
    fraud_flag: bool = False
    amount: int = 0
    human_approved: bool = False
    approver_role: Optional[str] = None
    session_write_count: int = 0


@dataclass(frozen=True)
class GateResult:
    """The gate's answer.

    Args:
        outcome: the verdict (Outcome).
        rule_id: the rule that produced it (Rule).
    """

    outcome: Outcome
    rule_id: Rule
