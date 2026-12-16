"""A claim's conversation is saved by thread: it continues, it does not mix, and it survives a cut-off run."""
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from claims_agent.accounts import load_accounts
from claims_agent.agent.claim_session import ask_about_claim, run_claim_agent
from claims_agent.agent.conversation import (INTERRUPTED_TOOL_TEXT, ClaimLocks, ConversationEntry, Speaker,
                                             conversation_entries, saved_messages, unanswered_tool_calls)
from claims_agent.agent.run_limits import RunLimits
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.llm.scripted_model import ScriptedChatModel
from claims_agent.tool_names import ToolName

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
IDENTITY = load_accounts(DATA_DIR)["A01"].identity
POLICY = PolicyClauses(DATA_DIR)


def payout_call(call_id, claim_id="CL-1002"):
    """A model reply that asks for a payout.

    Args:
        call_id: unique id of the tool call (str).
        claim_id: the claim to compute (str).
    Returns:
        AIMessage: the reply.
    """
    return AIMessage(content="", tool_calls=[{"name": ToolName.CALCULATE_PAYOUT, "args": {"claim_id": claim_id}, "id": call_id}])


def talk(model, saver, claim_id, text, limits=None):
    """Say something to the agent about a claim, with the saved conversation of that claim.

    Args:
        model: the scripted model (ScriptedChatModel).
        saver: the checkpoint saver (InMemorySaver).
        claim_id: the claim (str).
        text: what the person says (str).
        limits: run caps (RunLimits or None).
    Returns:
        ClaimRunResult: what the run produced.
    """
    return ask_about_claim(model, CsvClaimRepository(DATA_DIR), InMemoryAuditLog(), InMemoryApprovalQueue(), IDENTITY, claim_id,
                           text, POLICY, limits=limits, checkpointer=saver)


def test_a_second_message_continues_the_same_conversation():
    saver, model = InMemorySaver(), ScriptedChatModel(replies=[AIMessage(content="Hello."), AIMessage(content="The payout is 16,000,000.")])
    talk(model, saver, "CL-1002", "First question")
    talk(model, saver, "CL-1002", "Second question")
    seen_by_second_call = [m.content for m in model.calls[1] if isinstance(m, HumanMessage)]
    assert seen_by_second_call == ["First question", "Second question"]


def test_two_claims_do_not_share_a_conversation():
    saver, model = InMemorySaver(), ScriptedChatModel(replies=[AIMessage(content="a"), AIMessage(content="b")])
    talk(model, saver, "CL-1002", "About one")
    talk(model, saver, "CL-1003", "About two")
    assert [m.content for m in model.calls[1] if isinstance(m, HumanMessage)] == ["About two"]
    assert conversation_entries(saver, "CL-1003") == [ConversationEntry(Speaker.USER, "About two"), ConversationEntry(Speaker.AGENT, "b")]


def test_the_tool_calls_of_a_run_are_only_its_own():
    saver = InMemorySaver()
    model = ScriptedChatModel(replies=[payout_call("c1"), AIMessage(content="done"), AIMessage(content="no tools now")])
    first = talk(model, saver, "CL-1002", "Compute")
    second = talk(model, saver, "CL-1002", "Thanks")
    assert [c.name for c in first.tool_calls] == [ToolName.CALCULATE_PAYOUT] and second.tool_calls == []


def test_the_run_caps_count_each_run_not_the_whole_conversation():
    saver = InMemorySaver()
    limits = RunLimits(max_model_calls=2)
    replies = [payout_call("a1"), AIMessage(content="one"), payout_call("b1"), AIMessage(content="two")]
    model = ScriptedChatModel(replies=replies)
    assert talk(model, saver, "CL-1002", "first", limits).stop_reason is None
    assert talk(model, saver, "CL-1002", "second", limits).stop_reason is None


def test_the_conversation_lists_what_a_person_reads_and_nothing_else():
    saver = InMemorySaver()
    model = ScriptedChatModel(replies=[payout_call("c1"), AIMessage(content="The payout is 16,000,000 VND.")])
    run_claim_agent(model, CsvClaimRepository(DATA_DIR), InMemoryAuditLog(), InMemoryApprovalQueue(), IDENTITY, "CL-1002", POLICY, checkpointer=saver)
    entries = conversation_entries(saver, "CL-1002")
    assert [e.speaker for e in entries] == [Speaker.USER, Speaker.AGENT]
    assert entries[1].text == "The payout is 16,000,000 VND."


def test_a_claim_without_a_saved_conversation_has_no_entries():
    assert conversation_entries(InMemorySaver(), "CL-1002") == [] and conversation_entries(None, "CL-1002") == []


def test_a_conversation_cut_off_while_a_tool_ran_is_repaired_before_the_next_message():
    saver = InMemorySaver()
    talk(ScriptedChatModel(replies=[AIMessage(content="ok")]), saver, "CL-1002", "start")
    # the process died after the model asked for a tool and before the result was saved
    from claims_agent.agent.tool_agent import build_agent
    agent = build_agent(ScriptedChatModel(replies=[]), [], checkpointer=saver)
    agent.update_state({"configurable": {"thread_id": "claim:CL-1002"}}, {"messages": [payout_call("lost")]})
    assert [c["id"] for c in unanswered_tool_calls(saved_messages(saver, "CL-1002"))] == ["lost"]
    model = ScriptedChatModel(replies=[AIMessage(content="back again")])
    assert talk(model, saver, "CL-1002", "are you there?").answer == "back again"
    closing = [m for m in model.calls[0] if isinstance(m, ToolMessage)]
    assert [(m.tool_call_id, m.content) for m in closing] == [("lost", INTERRUPTED_TOOL_TEXT)]
    assert unanswered_tool_calls(saved_messages(saver, "CL-1002")) == []


def test_the_same_claim_gets_the_same_lock_and_another_claim_another():
    locks = ClaimLocks()
    assert locks.lock_for("CL-1002") is locks.lock_for("CL-1002") and locks.lock_for("CL-1002") is not locks.lock_for("CL-1003")
