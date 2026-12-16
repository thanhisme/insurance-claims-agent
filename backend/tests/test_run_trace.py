"""The run recorder writes down every model call and tool call, with tokens, time, blocks and cost."""
from pathlib import Path

from langchain_core.messages import AIMessage

from claims_agent.agent.tool_agent import ask_agent, build_agent
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.llm.scripted_model import ScriptedChatModel
from claims_agent.run_trace.pricing import cost_usd
from claims_agent.run_trace.recorder import RunRecorder
from claims_agent.run_trace.trace import StepKind
from claims_agent.tool_names import ToolName
from claims_agent.tools.read_tools import build_read_tools

REPOSITORY = CsvClaimRepository(Path(__file__).resolve().parents[2] / "data" / "csv")


def traced_run(replies):
    """Run the agent on prepared replies with a recorder attached.

    Args:
        replies: model replies in order (list[AIMessage]).
    Returns:
        RunTrace: what the recorder wrote down.
    """
    recorder = RunRecorder()
    ask_agent(build_agent(ScriptedChatModel(replies=replies), build_read_tools(REPOSITORY)), "Handle claim CL-1002", [recorder])
    return recorder.trace()


def payout_call(call_id, claim_id="CL-1002"):
    """A model reply that asks for a payout calculation, with token counts.

    Args:
        call_id: unique id of the tool call (str).
        claim_id: claim to calculate (str).
    Returns:
        AIMessage: the reply.
    """
    return AIMessage(content="", tool_calls=[{"name": ToolName.CALCULATE_PAYOUT, "args": {"claim_id": claim_id}, "id": call_id}],
                     usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110})


def test_the_trace_counts_model_calls_tool_calls_and_tokens():
    final = AIMessage(content="Done.", usage_metadata={"input_tokens": 200, "output_tokens": 20, "total_tokens": 220})
    trace = traced_run([payout_call("c1"), final])
    assert (trace.model_calls, trace.tool_calls, trace.blocked_calls) == (2, 1, 0)
    assert (trace.input_tokens, trace.output_tokens) == (300, 30)
    assert [s.kind for s in trace.steps].count(StepKind.TOOL) == 1 and trace.seconds >= 0


def test_a_tool_result_that_starts_with_blocked_is_marked_blocked():
    recorder = RunRecorder()
    recorder.on_tool_start({"name": ToolName.CALCULATE_PAYOUT}, "{}", run_id="t1")
    recorder.on_tool_end("BLOCKED: this claim is not yours", run_id="t1")
    recorder.on_tool_start({"name": ToolName.CALCULATE_PAYOUT}, "{}", run_id="t2")
    recorder.on_tool_end("payout 16000000", run_id="t2")
    trace = recorder.trace()
    assert [s.blocked for s in trace.steps] == [True, False] and trace.blocked_calls == 1


def test_a_failing_tool_is_recorded_with_its_error_type():
    recorder = RunRecorder()
    recorder.on_tool_start({"name": ToolName.CALCULATE_PAYOUT}, "{}", run_id="t1")
    recorder.on_tool_error(KeyError("x"), run_id="t1")
    assert recorder.trace().steps[0].error == "KeyError"


def test_the_trace_is_priced_when_the_model_has_a_list_price():
    from langchain_core.outputs import ChatGeneration, LLMResult
    recorder = RunRecorder()
    recorder.on_chat_model_start({}, [], run_id="m1", metadata={"ls_model_name": "claude-haiku-5-5"})
    message = AIMessage(content="ok", usage_metadata={"input_tokens": 1_000_000, "output_tokens": 1_000_000, "total_tokens": 2_000_000})
    recorder.on_llm_end(LLMResult(generations=[[ChatGeneration(message=message)]]), run_id="m1")
    assert recorder.trace().cost_usd == 0.60


def test_an_unknown_model_has_no_cost_and_a_known_one_is_priced_per_million_tokens():
    assert traced_run([AIMessage(content="Done.")]).cost_usd is None
    assert cost_usd("claude-haiku-5-5", 1_000_000, 1_000_000) == 0.60
    assert cost_usd("some-free-model", 10, 10) is None


def test_a_tool_run_inside_another_tool_run_is_not_a_second_call():
    recorder = RunRecorder()
    recorder.on_tool_start({"name": "outer"}, "{}", run_id="outer")
    recorder.on_tool_start({"name": "inner"}, "{}", run_id="inner", parent_run_id="outer")
    recorder.on_tool_end("inner result", run_id="inner")
    recorder.on_tool_end("outer result", run_id="outer")
    assert [s.name for s in recorder.trace().steps] == ["outer"]
