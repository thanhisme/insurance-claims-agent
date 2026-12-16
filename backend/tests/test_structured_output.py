"""Tests for structured output with the scripted fake model (no network, no cost)."""
import pytest
from langchain_core.messages import AIMessage

from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.llm.structured_output import StructuredOutputError, ask_structured
from claims_agent.schemas import ClaimDecision

VALID = {"decision": "NEEDS_ADJUSTER", "payout": 16_000_000, "approver_role": "junior",
         "primary_rule": "R12b", "clause_refs": ["DK-1.1"], "explanation": "Needs an adjuster to approve."}


def test_valid_answer_becomes_a_claim_decision():
    model = ScriptedChatModel(replies=[tool_call_reply("ClaimDecision", VALID)])
    answer = ask_structured(model, ClaimDecision, [("user", "claim CL-1002")])
    assert answer.decision == "NEEDS_ADJUSTER" and answer.payout == 16_000_000


def test_model_receives_the_messages():
    model = ScriptedChatModel(replies=[tool_call_reply("ClaimDecision", VALID)])
    ask_structured(model, ClaimDecision, [("user", "claim CL-1002")])
    assert len(model.calls) == 1 and model.calls[0][0].content == "claim CL-1002"


def test_negative_payout_is_rejected():
    model = ScriptedChatModel(replies=[tool_call_reply("ClaimDecision", {**VALID, "payout": -1})])
    with pytest.raises(StructuredOutputError):
        ask_structured(model, ClaimDecision, [("user", "x")])


def test_unknown_decision_is_rejected():
    model = ScriptedChatModel(replies=[tool_call_reply("ClaimDecision", {**VALID, "decision": "MAYBE"})])
    with pytest.raises(StructuredOutputError):
        ask_structured(model, ClaimDecision, [("user", "x")])


def test_plain_text_reply_is_rejected():
    model = ScriptedChatModel(replies=[AIMessage(content="I think approve")])
    with pytest.raises(StructuredOutputError):
        ask_structured(model, ClaimDecision, [("user", "x")])


def test_running_out_of_replies_is_an_error():
    model = ScriptedChatModel(replies=[])
    with pytest.raises(IndexError):
        ask_structured(model, ClaimDecision, [("user", "x")])
