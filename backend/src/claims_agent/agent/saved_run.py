"""Rebuild the last run on a claim from its saved conversation, so a reloaded page can show it again."""
from langchain_core.messages import AIMessage, HumanMessage

from claims_agent.agent.claim_session import ClaimRunResult, answer_tokens, tool_call_records
from claims_agent.agent.conversation import saved_messages
from claims_agent.agent.limit_middleware import stop_reason_of
from claims_agent.agent.message_text import message_text


def last_run(checkpointer, claim_id):
    """Read what the last message to the agent about this claim led to.

    Args:
        checkpointer: a LangGraph checkpoint saver, or None when nothing is kept.
        claim_id: the claim (str).
    Returns:
        ClaimRunResult or None: without trace and evidence, which have their own stores; None when the agent was never
        run on this claim.
    """
    messages = saved_messages(checkpointer, claim_id)
    starts = [position for position, message in enumerate(messages) if isinstance(message, HumanMessage)]
    if not starts:
        return None
    run = messages[starts[-1]:]
    answer = message_text(run[-1]) if isinstance(run[-1], AIMessage) else ""  # a broken-off run ends on a tool
    return ClaimRunResult(answer, tool_call_records(run), stop_reason_of(messages), answer_tokens=answer_tokens(run))
