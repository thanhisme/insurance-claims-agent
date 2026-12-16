"""An agent run that reaches a cap stops and says which one; a normal run is untouched."""
from pathlib import Path

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage

from claims_agent.agent.limit_middleware import RunLimitMiddleware, StopReason
from claims_agent.agent.run_limits import RunLimits
from claims_agent.agent.tool_agent import ask_agent, build_agent
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.llm.scripted_model import ScriptedChatModel
from claims_agent.tool_names import ToolName
from claims_agent.tools.read_tools import build_read_tools

REPOSITORY = CsvClaimRepository(Path(__file__).resolve().parents[2] / "data" / "csv")


def payout_call(call_id, tokens=0):
    """A model reply that asks for the payout of CL-1002.

    Args:
        call_id: unique id of the tool call (str).
        tokens: total tokens the reply reports (int >= 0); 0 reports none.
    Returns:
        AIMessage: the reply.
    """
    usage = {"input_tokens": tokens, "output_tokens": 0, "total_tokens": tokens} if tokens else None
    return AIMessage(content="", tool_calls=[{"name": ToolName.CALCULATE_PAYOUT, "args": {"claim_id": "CL-1002"}, "id": call_id}],
                     usage_metadata=usage)


def run(replies, limits):
    """Run the agent on prepared replies under the given caps.

    Args:
        replies: model replies in order (list[AIMessage]).
        limits: the caps (RunLimits).
    Returns:
        tuple: (the ask_agent result, the fake model).
    """
    model = ScriptedChatModel(replies=replies)
    return ask_agent(build_agent(model, build_read_tools(REPOSITORY), limits=limits), "Handle claim CL-1002"), model


def test_a_run_inside_the_caps_is_not_stopped():
    result, _ = run([payout_call("c1"), AIMessage(content="Done.")], RunLimits())
    assert result["stop_reason"] is None and result["answer"] == "Done."


def test_a_model_that_never_stops_calling_tools_is_ended_by_the_model_call_cap():
    result, model = run([payout_call(f"c{i}") for i in range(20)], RunLimits(max_model_calls=3, max_tool_calls=50))
    assert result["stop_reason"] == StopReason.MAX_MODEL_CALLS and len(model.calls) == 3
    assert "not finished" in result["answer"]


def test_a_call_past_the_tool_cap_is_refused_before_the_tool_runs():
    result, _ = run([payout_call("c1"), payout_call("c2"), AIMessage(content="never reached")],
                    RunLimits(max_tool_calls=1, max_model_calls=8))
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert result["stop_reason"] == StopReason.MAX_TOOL_CALLS
    assert "16000000" in tool_messages[0].content and tool_messages[1].content.startswith("BLOCKED")


def test_parallel_calls_in_one_turn_cannot_slip_past_the_tool_cap():
    many = AIMessage(content="", tool_calls=[{"name": ToolName.CALCULATE_PAYOUT, "args": {"claim_id": "CL-1002"}, "id": f"p{i}"} for i in range(5)])
    result, _ = run([many, AIMessage(content="never reached")], RunLimits(max_tool_calls=2))
    outputs = [m.content for m in result["messages"] if isinstance(m, ToolMessage)]
    assert sum(not o.startswith("BLOCKED") for o in outputs) == 2 and result["stop_reason"] == StopReason.MAX_TOOL_CALLS


def test_the_token_budget_ends_the_run():
    result, model = run([payout_call("c1", tokens=900), payout_call("c2", tokens=900), AIMessage(content="never reached")],
                        RunLimits(max_total_tokens=1000))
    assert result["stop_reason"] == StopReason.MAX_TOTAL_TOKENS and len(model.calls) == 2


def test_the_time_cap_ends_the_run():
    now = [0.0]

    def clock():
        """A fake clock that moves 40 seconds every time it is read."""
        now[0] += 40
        return now[0]

    model = ScriptedChatModel(replies=[payout_call("c1"), payout_call("c2"), AIMessage(content="never reached")])
    agent = create_agent(model, build_read_tools(REPOSITORY), middleware=[RunLimitMiddleware(RunLimits(max_seconds=50), clock=clock)])
    result = ask_agent(agent, "Handle claim CL-1002")
    assert result["stop_reason"] == StopReason.MAX_SECONDS and len(model.calls) < 3


def test_the_counters_restart_for_each_run_of_the_same_agent():
    model = ScriptedChatModel(replies=[payout_call("a1"), AIMessage(content="one"), payout_call("b1"), AIMessage(content="two")])
    agent = build_agent(model, build_read_tools(REPOSITORY), limits=RunLimits(max_tool_calls=1))
    assert ask_agent(agent, "first")["stop_reason"] is None
    assert ask_agent(agent, "second")["stop_reason"] is None


def test_a_run_with_the_guardrail_middleware_reaches_the_model_call_cap_before_langgraphs_own_step_cap():
    from claims_agent.guardrails.nemo_rails import build_nemo_middleware
    model = ScriptedChatModel(replies=[payout_call(f"c{i}") for i in range(20)])
    result = ask_agent(build_agent(model, build_read_tools(REPOSITORY), limits=RunLimits(max_tool_calls=50), rails=build_nemo_middleware()),
                       "Handle claim CL-1002")
    assert result["stop_reason"] == StopReason.MAX_MODEL_CALLS and len(model.calls) == 8
