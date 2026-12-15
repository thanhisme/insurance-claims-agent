"""Plain data passed to and returned by the policy gate."""
from dataclasses import dataclass
from typing import Optional

ROLES = ("junior", "senior", "manager", "system")
OUTCOMES = ("ALLOW", "DENY", "REQUIRE_APPROVAL", "ALLOW_REDACTED")


@dataclass(frozen=True)
class GateRequest:
    """Everything the gate needs to judge one tool call. All of it is set by code, never by the model.

    Args:
        role: who calls the tool: "junior", "senior", "manager" or "system" (str).
        tool: name of the tool about to run, for example "issue_payment" (str).
        user_id: id of the caller, for example "A01" (str or None).
        assigned_to: adjuster the claim is assigned to; None or "" when unassigned (str or None).
        fraud_flag: the claim is already flagged as fraud (bool).
        amount: amount of the order in VND (int >= 0).
        human_approved: a person has approved this payment (bool).
        approver_role: role of that person when the system executes the payment (str or None).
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
        outcome: one of OUTCOMES (str).
        rule_id: the rule that produced the outcome, for example "G02"; "-" when no rule applies (str).
    """

    outcome: str
    rule_id: str
