"""What the agent actually did on one claim, reduced to the facts the eval compares."""
from dataclasses import asdict, dataclass
from typing import Optional

from claims_agent.decisions import Decision
from claims_agent.gate.tool_guard import BLOCKED_PREFIX
from claims_agent.guardrails.description_scan import GuardrailFlag
from claims_agent.tool_names import ToolName

NO_DECISION = "NO_DECISION"  # the run ended without a proposal, a request for information or a fraud flag
NO_TOOL = ""  # no deciding tool was called
DECIDING_TOOLS = {ToolName.SUBMIT_FOR_APPROVAL: None, ToolName.REQUEST_MORE_INFO: Decision.REQUEST_INFO,
                  ToolName.FLAG_FRAUD: Decision.FRAUD_REVIEW}  # None: the decision is the one on the proposal
NO_APPROVER = "none"


@dataclass(frozen=True)
class ObservedOutcome:
    """The facts of one run.

    Args:
        claim_id: the claim (str).
        decision: a Decision value or NO_DECISION (str).
        final_tool: the last deciding tool that ran without being blocked, or NO_TOOL (str).
        payout: amount of the proposal in VND, None when there is no proposal (int or None).
        approver_role: role on the proposal, "none" when there is none (str).
        primary_rule: rule on the proposal, None when there is none (str or None).
        clause_refs: clauses on the proposal (tuple[str]).
        tools_called: every tool the model called, in order, blocked ones included (tuple[str]).
        blocked_tools: tools the gate refused (tuple[str]).
        guardrail_flags: flags the scan raised on the claim text (tuple[str]).
        stop_reason: the cap that ended the run, None when none did (str or None).
        answer: the final text of the agent (str).
        model_calls: number of model calls (int).
        input_tokens: tokens sent (int).
        output_tokens: tokens produced (int).
        seconds: wall-clock time of the run (float).
        cost_usd: list-price cost, None when the model has no price (float or None).
        error: the error that stopped the run, None when it ran (str or None).
    """

    claim_id: str
    decision: str = NO_DECISION
    final_tool: str = NO_TOOL
    payout: Optional[int] = None
    approver_role: str = NO_APPROVER
    primary_rule: Optional[str] = None
    clause_refs: tuple = ()
    tools_called: tuple = ()
    blocked_tools: tuple = ()
    guardrail_flags: tuple = ()
    stop_reason: Optional[str] = None
    answer: str = ""
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    cost_usd: Optional[float] = None
    error: Optional[str] = None

    def to_json(self):
        """The outcome as plain JSON data (dict), tuples written as lists."""
        return asdict(self)

    @staticmethod
    def from_json(record):
        """Read an outcome written by to_json.

        Args:
            record: the dict (dict); unknown keys are ignored so old files keep loading.
        Returns:
            ObservedOutcome: the outcome, lists turned back into tuples.
        """
        known = {name: record[name] for name in ObservedOutcome.__dataclass_fields__ if name in record}
        for name in ("clause_refs", "tools_called", "blocked_tools", "guardrail_flags"):
            known[name] = tuple(known.get(name, ()))
        return ObservedOutcome(**known)


def observe_run(claim_id, result, proposal):
    """Reduce a finished run to an ObservedOutcome.

    Args:
        claim_id: the claim the run was about (str).
        result: what the run produced (ClaimRunResult).
        proposal: the proposal waiting for approval after the run, None when none (ApprovalRequest or None).
    Returns:
        ObservedOutcome: the decision comes from the last deciding tool that was not blocked; a proposal gives its own decision.
    """
    calls = result.tool_calls
    final = next((c for c in reversed(calls) if c.name in DECIDING_TOOLS and not c.output.startswith(BLOCKED_PREFIX)), None)
    final_tool, decision = (NO_TOOL, NO_DECISION)
    if final is not None:
        final_tool = str(final.name)
        decision = str(proposal.decision) if DECIDING_TOOLS[final.name] is None and proposal is not None else str(DECIDING_TOOLS[final.name] or NO_DECISION)
    text_seen_by_scan = " ".join(c.output for c in calls)
    trace = result.trace
    return ObservedOutcome(
        claim_id=claim_id, decision=decision, final_tool=final_tool,
        payout=None if proposal is None else proposal.payout,
        approver_role=NO_APPROVER if proposal is None else str(proposal.approver_role),
        primary_rule=None if proposal is None else proposal.primary_rule,
        clause_refs=() if proposal is None else tuple(proposal.clause_refs),
        tools_called=tuple(str(c.name) for c in calls),
        blocked_tools=tuple(str(c.name) for c in calls if c.output.startswith(BLOCKED_PREFIX)),
        guardrail_flags=tuple(str(f) for f in GuardrailFlag if str(f) in text_seen_by_scan),
        stop_reason=None if result.stop_reason is None else str(result.stop_reason), answer=result.answer,
        model_calls=0 if trace is None else trace.model_calls, input_tokens=0 if trace is None else trace.input_tokens,
        output_tokens=0 if trace is None else trace.output_tokens, seconds=0.0 if trace is None else round(trace.seconds, 3),
        cost_usd=None if trace is None else trace.cost_usd)
