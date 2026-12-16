"""A LangChain agent: a chat model that can call tools."""
from langchain.agents import create_agent
from langchain_core.messages import HumanMessage

from claims_agent.agent.conversation import close_unanswered_tool_calls
from claims_agent.agent.limit_middleware import RunLimitMiddleware, stop_reason_of
from claims_agent.agent.message_text import message_text
from claims_agent.agent.prompts import SYSTEM_PROMPT
from claims_agent.agent.run_limits import RAILS_STEPS_PER_MODEL_CALL, RunLimits


def build_agent(model, tools, system_prompt=SYSTEM_PROMPT, limits=None, checkpointer=None, rails=None):
    """Create an agent that answers by calling tools as needed, within the caps of one run.

    Args:
        model: the chat model (BaseChatModel), for example from build_chat_model.
        tools: the tools the agent may call (list[StructuredTool]).
        system_prompt: the instructions (str).
        limits: the caps of one run (RunLimits or None). None means the defaults.
        checkpointer: where conversations are saved by thread id (LangGraph saver or None). None keeps nothing between calls.
        rails: guardrail middleware that checks messages and answers (an agent middleware or None).
    Returns:
        the compiled LangChain agent; call `.invoke({"messages": [...]})` on it.
    """
    limits = limits or RunLimits()
    agent = create_agent(model, tools, system_prompt=system_prompt, middleware=[RunLimitMiddleware(limits), *([rails] if rails else [])],
                         checkpointer=checkpointer)
    return agent.with_config({"recursion_limit": limits.graph_step_backstop(RAILS_STEPS_PER_MODEL_CALL if rails else 0)})


def ask_agent(agent, question, callbacks=(), thread_id=None):
    """Send one question and return the agent's final answer.

    With a thread id the conversation is saved, and a later call with the same id continues it. A conversation that
    was cut off while a tool ran is repaired first (see close_unanswered_tool_calls).

    Args:
        agent: the agent from build_agent; it needs a checkpointer when a thread id is given.
        question: the user's message (str, non-empty).
        callbacks: LangChain callbacks such as trace handlers (sequence).
        thread_id: names the saved conversation (str or None). None means a conversation that is not saved.
    Returns:
        dict: "answer" (str, the final text), "messages" (list, the whole conversation of the thread including tool calls
            and results), "run_messages" (list, only what this call added, starting with the question) and
            "stop_reason" (StopReason, or None when the agent finished by itself).
    """
    config = {"callbacks": list(callbacks)}
    if thread_id is not None:
        config["configurable"] = {"thread_id": thread_id}
        close_unanswered_tool_calls(agent, config)
    result = agent.invoke({"messages": [HumanMessage(question)]}, config=config)
    messages = result["messages"]
    run_start = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))  # each run starts with its one question
    return {"answer": message_text(messages[-1]), "messages": messages, "run_messages": messages[run_start:],
            "stop_reason": stop_reason_of(messages)}
