"""The agent with read tools, driven by the scripted fake model (no network, no cost)."""
import json
from pathlib import Path

from langchain_core.messages import AIMessage, ToolMessage

from claims_agent.agent.tool_agent import ask_agent, build_agent
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.tool_names import ToolName
from claims_agent.tools.read_tools import CLAIM_NOT_FOUND_MESSAGE, build_read_tools

REPOSITORY = CsvClaimRepository(Path(__file__).resolve().parents[2] / "data" / "csv")


def run(replies, question="Handle claim CL-1002"):
    """Run the agent with prepared model replies.

    Args:
        replies: what the fake model answers, in order (list[AIMessage]).
        question: the user's message (str).
    Returns:
        tuple: (the ask_agent result, the fake model).
    """
    model = ScriptedChatModel(replies=replies)
    return ask_agent(build_agent(model, build_read_tools(REPOSITORY)), question), model


def tool_results(result):
    """Collect the tool messages of a run.

    Args:
        result: the ask_agent result (dict).
    Returns:
        list[ToolMessage]: tool outputs in the order they happened.
    """
    return [m for m in result["messages"] if isinstance(m, ToolMessage)]


def test_agent_reads_the_claim_computes_the_payout_and_answers():
    result, model = run([
        tool_call_reply(ToolName.GET_CLAIM_DETAILS, {"claim_id": "CL-1002"}),
        tool_call_reply(ToolName.CALCULATE_PAYOUT, {"claim_id": "CL-1002"}),
        AIMessage(content="The payout is 16,000,000 VND."),
    ])
    details, payout = (json.loads(m.content) for m in tool_results(result))
    assert details["claim_id"] == "CL-1002" and payout["payout"] == 16_000_000
    assert result["answer"] == "The payout is 16,000,000 VND." and len(model.calls) == 3


def test_internal_fields_are_hidden_from_the_agent():
    result, _ = run([tool_call_reply(ToolName.GET_CLAIM_DETAILS, {"claim_id": "CL-1002"}), AIMessage(content="ok")])
    details = json.loads(tool_results(result)[0].content)
    assert not {"status", "fraud_flag", "assigned_adjuster_id"} & set(details)


def test_tool_output_is_sent_back_to_the_model():
    result, model = run([tool_call_reply(ToolName.CALCULATE_PAYOUT, {"claim_id": "CL-1002"}), AIMessage(content="ok")])
    assert "16000000" in model.calls[1][-1].content


def test_unknown_claim_comes_back_as_a_message_not_a_crash():
    result, _ = run([tool_call_reply(ToolName.GET_CLAIM_DETAILS, {"claim_id": "CL-9999"}), AIMessage(content="Not found.")])
    assert tool_results(result)[0].content == CLAIM_NOT_FOUND_MESSAGE and result["answer"] == "Not found."


def test_the_model_sees_the_read_tools_by_name():
    names = {tool.name for tool in build_read_tools(REPOSITORY)}
    assert names == {ToolName.GET_CLAIM_DETAILS, ToolName.CHECK_FRAUD_SIGNALS, ToolName.CALCULATE_PAYOUT}
