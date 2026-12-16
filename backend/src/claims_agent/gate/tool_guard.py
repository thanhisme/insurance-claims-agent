"""Wraps a LangChain tool so the gate runs first and the tool body only runs when the gate allows it."""
from langchain_core.tools import StructuredTool

from claims_agent.gate.outcomes import BLOCKING_OUTCOMES, Outcome
from claims_agent.gate.redaction import redact_customer_profile

CLAIM_ID_ARGUMENT = "claim_id"  # argument names the gate reads from a tool call
AMOUNT_ARGUMENT = "amount"
BLOCKED_PREFIX = "BLOCKED"  # start of the text the model gets back when the tool was not run


def guard_tool(tool, guard):
    """Return a copy of a tool that cannot run without the gate's permission.

    The gate sees only the tool name, `claim_id` and `amount` from the model's arguments. Identity, approvals and
    the write count come from the SessionGuard, so the model cannot grant itself an approval.

    Args:
        tool: the tool to protect (StructuredTool).
        guard: the session's guard (SessionGuard).
    Returns:
        StructuredTool: same name, description and arguments as `tool`. When blocked it returns a text starting
        with BLOCKED_PREFIX naming the outcome and rule, and the original tool is not called.
    """
    def run(**arguments):
        """Gate the call, run the original tool if allowed, and redact personal data when the gate says so."""
        result = guard.authorize(tool.name, arguments.get(CLAIM_ID_ARGUMENT), int(arguments.get(AMOUNT_ARGUMENT) or 0))
        if result.outcome in BLOCKING_OUTCOMES:
            return (f"{BLOCKED_PREFIX}: {result.outcome} by rule {result.rule_id}. The tool was not run, so nothing is known about the claim. "
                    "Tell the user this action is not permitted for them; do not give any amount.")
        output = tool.invoke(arguments)
        guard.mark_executed(tool.name)
        if result.outcome == Outcome.ALLOW_REDACTED and isinstance(output, dict):
            return redact_customer_profile(output)
        return output

    return StructuredTool(name=tool.name, description=tool.description, args_schema=tool.args_schema, func=run)
