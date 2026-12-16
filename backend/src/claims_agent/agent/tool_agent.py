"""A LangChain agent: a chat model that can call tools."""
from langchain.agents import create_agent

from claims_agent.agent.limit_middleware import RunLimitMiddleware, stop_reason_of
from claims_agent.agent.prompts import SYSTEM_PROMPT
from claims_agent.agent.run_limits import RunLimits


def build_agent(model, tools, system_prompt=SYSTEM_PROMPT, limits=None):
    """Create an agent that answers by calling tools as needed, within the caps of one run.

    Args:
        model: the chat model (BaseChatModel), for example from build_chat_model.
        tools: the tools the agent may call (list[StructuredTool]).
        system_prompt: the instructions (str).
        limits: the caps of one run (RunLimits or None). None means the defaults.
    Returns:
        the compiled LangChain agent; call `.invoke({"messages": [...]})` on it.
    """
    limits = limits or RunLimits()
    agent = create_agent(model, tools, system_prompt=system_prompt, middleware=[RunLimitMiddleware(limits)])
    return agent.with_config({"recursion_limit": limits.graph_step_backstop})


def message_text(message):
    """Get the plain text of a message, whether the provider returned a string or a list of content blocks.

    Args:
        message: a LangChain message (BaseMessage).
    Returns:
        str: the text, blocks joined; empty string when there is none.
    """
    content = message.content
    if isinstance(content, str):
        return content
    return "".join(block.get("text", "") for block in content if isinstance(block, dict))


def ask_agent(agent, question, callbacks=()):
    """Send one question and return the agent's final answer.

    Args:
        agent: the agent from build_agent.
        question: the user's message (str, non-empty).
        callbacks: LangChain callbacks such as trace handlers (sequence).
    Returns:
        dict: "answer" (str, the final text), "messages" (list, the whole conversation including tool calls and results)
            and "stop_reason" (StopReason, or None when the agent finished by itself).
    """
    result = agent.invoke({"messages": [("user", question)]}, config={"callbacks": list(callbacks)})
    return {"answer": message_text(result["messages"][-1]), "messages": result["messages"],
            "stop_reason": stop_reason_of(result["messages"])}
