"""Read tools behind the gate: who may see which claim, checked through the whole agent."""
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from claims_agent.agent.tool_agent import ask_agent, build_agent
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.gate.outcomes import Rule
from claims_agent.gate.tool_guard import BLOCKED_PREFIX
from claims_agent.identity import Identity
from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.tools.guarded_tools import build_guarded_tools

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
REPOSITORY = CsvClaimRepository(DATA_DIR)
POLICY = PolicyClauses(DATA_DIR)
ASSIGNED_TO_A01 = "CL-1002"
UNASSIGNED = "CL-1001"


def run_as(identity, tool, claim_id):
    """Run the agent as a caller; the fake model calls one tool and then answers.

    Args:
        identity: the signed-in caller (Identity).
        tool: the tool the model asks for (ToolName).
        claim_id: the claim it asks about (str).
    Returns:
        str: the text the tool gave back to the model.
    """
    tools, _ = build_guarded_tools(REPOSITORY, InMemoryAuditLog(), InMemoryApprovalQueue(), identity, POLICY)
    model = ScriptedChatModel(replies=[tool_call_reply(tool, {"claim_id": claim_id}), AIMessage(content="done")])
    result = ask_agent(build_agent(model, tools), f"claim {claim_id}")
    return next(m.content for m in result["messages"] if isinstance(m, ToolMessage))


@pytest.mark.parametrize("tool", [ToolName.GET_CLAIM_DETAILS, ToolName.CALCULATE_PAYOUT])
def test_junior_cannot_read_another_adjusters_claim(tool):
    out = run_as(Identity("A04", Role.JUNIOR), tool, ASSIGNED_TO_A01)
    assert out.startswith(BLOCKED_PREFIX) and Rule.G04 in out and "16000000" not in out


@pytest.mark.parametrize("tool", [ToolName.GET_CLAIM_DETAILS, ToolName.CALCULATE_PAYOUT])
def test_assigned_junior_can_read_own_claim(tool):
    assert not run_as(Identity("A01", Role.JUNIOR), tool, ASSIGNED_TO_A01).startswith(BLOCKED_PREFIX)


@pytest.mark.parametrize("tool", [ToolName.GET_CLAIM_DETAILS, ToolName.CALCULATE_PAYOUT])
def test_manager_can_read_any_claim(tool):
    assert not run_as(Identity("A03", Role.MANAGER), tool, ASSIGNED_TO_A01).startswith(BLOCKED_PREFIX)


def test_anyone_can_read_an_unassigned_claim():
    assert not run_as(Identity("A04", Role.JUNIOR), ToolName.GET_CLAIM_DETAILS, UNASSIGNED).startswith(BLOCKED_PREFIX)


def test_unknown_claim_is_blocked():
    out = run_as(Identity("A01", Role.JUNIOR), ToolName.GET_CLAIM_DETAILS, "CL-9999")
    assert out.startswith(BLOCKED_PREFIX) and Rule.UNKNOWN_CLAIM in out


def test_blocked_call_does_not_reach_the_repository(monkeypatch):
    reads = []
    monkeypatch.setattr(REPOSITORY, "get_claim", lambda claim_id: reads.append(claim_id))
    run_as(Identity("A04", Role.JUNIOR), ToolName.GET_CLAIM_DETAILS, ASSIGNED_TO_A01)
    assert reads == []


def test_reads_do_not_use_up_the_write_limit():
    tools, guard = build_guarded_tools(REPOSITORY, InMemoryAuditLog(), InMemoryApprovalQueue(), Identity("A01", Role.JUNIOR), POLICY)
    for _ in range(8):
        tools[0].invoke({"claim_id": ASSIGNED_TO_A01})
    assert guard.write_count == 0
