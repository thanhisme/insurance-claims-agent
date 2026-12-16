"""flag_fraud behind the gate: the flag sticks, blocks payment, and is safe to repeat."""
import json
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from claims_agent.agent.tool_agent import ask_agent, build_agent
from claims_agent.claims.audit_log import EventType
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.fraud_signals import FraudSignal
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.gate.outcomes import Outcome, Rule
from claims_agent.gate.tool_guard import BLOCKED_PREFIX
from claims_agent.identity import Identity
from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName
from claims_agent.tools.guarded_tools import build_guarded_tools
from claims_agent.tools.flag_fraud import ALREADY_FLAGGED_STATUS, FLAGGED_STATUS, TOO_FEW_SIGNALS_MESSAGE

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
SUSPECT_CLAIM = "CL-1061"  # unassigned, not flagged in the sample data
ALREADY_FLAGGED_CLAIM = "CL-034"  # flagged in the sample data, assigned to A02
ASSIGNED_TO_A01 = "CL-1002"
ONE_SIGNAL_CLAIM = "CL-1059"  # F1 only, assigned to A04
STORY_CLAIM = "CL-1062"  # F1, and a description that does not fit a flood claim
TWO_SIGNALS = [FraudSignal.F1_NEW_POLICY, FraudSignal.F3_INFLATED_QUOTE]  # what the records show on CL-1061


def make_session(identity):
    """Build guarded tools over a fresh repository, so flags never leak between tests.

    Args:
        identity: the caller (Identity).
    Returns:
        tuple: (tools by name, audit log, guard, repository).
    """
    repository, log = CsvClaimRepository(DATA_DIR), InMemoryAuditLog()
    tools, guard = build_guarded_tools(repository, log, InMemoryApprovalQueue(), identity, PolicyClauses(DATA_DIR))
    return {tool.name: tool for tool in tools}, log, guard, repository


def test_flag_is_recorded_and_stored():
    tools, log, _, repository = make_session(Identity("A03", Role.MANAGER))
    result = tools[ToolName.FLAG_FRAUD].invoke({"claim_id": SUSPECT_CLAIM, "signals": TWO_SIGNALS})
    [event] = log.events_for(SUSPECT_CLAIM)
    assert result["status"] == FLAGGED_STATUS and repository.get_scope(SUSPECT_CLAIM).fraud_flag
    assert (event.event_type, event.actor, event.detail) == (EventType.FRAUD_FLAGGED, "A03", "Signals: F1, F3")


def test_flagged_claim_blocks_payment_by_every_role():
    for role in (Role.SENIOR, Role.MANAGER, Role.SYSTEM):
        tools, _, guard, _ = make_session(Identity("A03", role))
        tools[ToolName.FLAG_FRAUD].invoke({"claim_id": SUSPECT_CLAIM, "signals": TWO_SIGNALS})
        result = guard.authorize(ToolName.ISSUE_PAYMENT, SUSPECT_CLAIM, 1_000)
        assert (result.outcome, result.rule_id) == (Outcome.DENY, Rule.G03)


def test_flagging_twice_writes_one_event():
    tools, log, _, _ = make_session(Identity("A03", Role.MANAGER))
    arguments = {"claim_id": SUSPECT_CLAIM, "signals": TWO_SIGNALS}
    tools[ToolName.FLAG_FRAUD].invoke(arguments)
    assert tools[ToolName.FLAG_FRAUD].invoke(arguments)["status"] == ALREADY_FLAGGED_STATUS and len(log.events) == 1


def test_senior_can_still_flag_a_claim_that_is_already_flagged():
    tools, log, _, _ = make_session(Identity("A02", Role.SENIOR))
    result = tools[ToolName.FLAG_FRAUD].invoke({"claim_id": ALREADY_FLAGGED_CLAIM, "signals": [FraudSignal.F1_NEW_POLICY]})
    assert result["status"] == ALREADY_FLAGGED_STATUS and log.events == []


def test_junior_cannot_flag_another_adjusters_claim():
    tools, log, _, repository = make_session(Identity("A04", Role.JUNIOR))
    out = tools[ToolName.FLAG_FRAUD].invoke({"claim_id": ASSIGNED_TO_A01, "signals": TWO_SIGNALS})
    assert out.startswith(BLOCKED_PREFIX) and Rule.G04 in out and log.events == []
    assert not repository.get_scope(ASSIGNED_TO_A01).fraud_flag


def test_a_made_up_signal_is_rejected():
    tools, log, _, _ = make_session(Identity("A03", Role.MANAGER))
    with pytest.raises(ValueError):
        tools[ToolName.FLAG_FRAUD].invoke({"claim_id": SUSPECT_CLAIM, "signals": ["F9"]})
    assert log.events == []


def test_flag_lives_in_the_repository_not_in_the_tool_state():
    tools, _, _, repository = make_session(Identity("A03", Role.MANAGER))
    tools[ToolName.FLAG_FRAUD].invoke({"claim_id": SUSPECT_CLAIM, "signals": TWO_SIGNALS})
    assert CsvClaimRepository(DATA_DIR).get_scope(SUSPECT_CLAIM).fraud_flag is False  # the CSV file is untouched
    assert repository.get_scope(SUSPECT_CLAIM).fraud_flag is True


def test_agent_flags_the_claim_through_the_tool():
    tools, log, _, _ = make_session(Identity("A03", Role.MANAGER))
    model = ScriptedChatModel(replies=[
        tool_call_reply(ToolName.FLAG_FRAUD, {"claim_id": SUSPECT_CLAIM, "signals": ["F1", "F3"]}),
        AIMessage(content="Flagged for suspected fraud."),
    ])
    result = ask_agent(build_agent(model, list(tools.values())), "Flag claim CL-1061")
    output = json.loads(next(m.content for m in result["messages"] if isinstance(m, ToolMessage)))
    assert output["status"] == FLAGGED_STATUS and len(log.events) == 1


def test_the_signals_come_from_the_records_not_from_what_the_model_lists():
    tools, log, _, _ = make_session(Identity("A03", Role.MANAGER))
    result = tools[ToolName.FLAG_FRAUD].invoke({"claim_id": SUSPECT_CLAIM, "signals": [FraudSignal.F2_MANY_PAID_CLAIMS, FraudSignal.F4_STORY_MISMATCH]})
    assert result["signals"] == ["F1", "F3", "F4"] and log.events[0].detail == "Signals: F1, F3, F4"


def test_a_claim_with_fewer_than_two_signals_is_not_flagged():
    tools, log, _, repository = make_session(Identity("A04", Role.JUNIOR))
    refused = tools[ToolName.FLAG_FRAUD].invoke({"claim_id": ONE_SIGNAL_CLAIM, "signals": TWO_SIGNALS})
    assert refused == TOO_FEW_SIGNALS_MESSAGE.format(found=1) and log.events == [] and not repository.get_scope(ONE_SIGNAL_CLAIM).fraud_flag


def test_the_models_own_story_judgment_makes_the_second_signal():
    tools, log, _, repository = make_session(Identity("A03", Role.MANAGER))
    result = tools[ToolName.FLAG_FRAUD].invoke({"claim_id": STORY_CLAIM, "signals": [FraudSignal.F4_STORY_MISMATCH]})
    assert result["status"] == FLAGGED_STATUS and result["signals"] == ["F1", "F4"] and repository.get_scope(STORY_CLAIM).fraud_flag
