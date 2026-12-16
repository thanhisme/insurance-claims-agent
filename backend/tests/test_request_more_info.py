"""request_more_info behind the gate: what it records, who may call it, and when it stops."""
import json
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from claims_agent.agent.tool_agent import ask_agent, build_agent
from claims_agent.claims.audit_log import EventType
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.gate.outcomes import Rule
from claims_agent.gate.tool_guard import BLOCKED_PREFIX
from claims_agent.identity import Identity
from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName
from claims_agent.tools.guarded_tools import build_guarded_tools
from claims_agent.tools.request_more_info import REQUESTED_STATUS, RequestableField

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
REPOSITORY = CsvClaimRepository(DATA_DIR)
POLICY = PolicyClauses(DATA_DIR)
THEFT_CLAIM_WITHOUT_REPORT = "CL-1053"  # unassigned, so any adjuster may act on it
OWN_CLAIM = "CL-1002"  # assigned to A01
POLICE_REPORT = {"claim_id": THEFT_CLAIM_WITHOUT_REPORT, "fields": [RequestableField.POLICE_REPORT_NUMBER]}


def make_session(identity=None):
    """Build guarded tools with a fresh audit log.

    Args:
        identity: the caller (Identity); defaults to junior A01.
    Returns:
        tuple: (tools by name, audit log, guard).
    """
    log = InMemoryAuditLog()
    tools, guard = build_guarded_tools(REPOSITORY, log, InMemoryApprovalQueue(), identity or Identity("A01", Role.JUNIOR), POLICY)
    return {tool.name: tool for tool in tools}, log, guard


def test_request_is_recorded_once_with_the_caller_as_actor():
    tools, log, _ = make_session()
    result = tools[ToolName.REQUEST_MORE_INFO].invoke(POLICE_REPORT)
    [event] = log.events_for(THEFT_CLAIM_WITHOUT_REPORT)
    assert result["status"] == REQUESTED_STATUS and result["fields"] == ["police_report_number"]
    assert (event.event_type, event.actor) == (EventType.INFO_REQUESTED, "A01") and "police_report_number" in event.detail


def test_claim_data_is_not_changed_by_the_request():
    tools, _, _ = make_session()
    before = REPOSITORY.get_claim(THEFT_CLAIM_WITHOUT_REPORT)
    tools[ToolName.REQUEST_MORE_INFO].invoke(POLICE_REPORT)
    assert REPOSITORY.get_claim(THEFT_CLAIM_WITHOUT_REPORT) == before


def test_junior_cannot_act_on_another_adjusters_claim():
    tools, log, _ = make_session(Identity("A04", Role.JUNIOR))
    out = tools[ToolName.REQUEST_MORE_INFO].invoke({"claim_id": OWN_CLAIM, "fields": [RequestableField.POLICE_REPORT_NUMBER]})
    assert out.startswith(BLOCKED_PREFIX) and Rule.G04 in out and log.events == []


def test_sixth_write_in_a_session_is_blocked():
    tools, log, guard = make_session()
    for _ in range(5):
        tools[ToolName.REQUEST_MORE_INFO].invoke(POLICE_REPORT)
    out = tools[ToolName.REQUEST_MORE_INFO].invoke(POLICE_REPORT)
    assert out.startswith(BLOCKED_PREFIX) and Rule.G05 in out and len(log.events) == 5 and guard.write_count == 5


def test_blocked_call_does_not_use_up_the_write_limit():
    tools, _, guard = make_session(Identity("A04", Role.JUNIOR))
    tools[ToolName.REQUEST_MORE_INFO].invoke({"claim_id": OWN_CLAIM, "fields": [RequestableField.POLICE_REPORT_NUMBER]})
    assert guard.write_count == 0


def test_the_model_cannot_ask_for_a_field_outside_the_list():
    tools, log, _ = make_session()
    with pytest.raises(ValueError):
        tools[ToolName.REQUEST_MORE_INFO].invoke({"claim_id": THEFT_CLAIM_WITHOUT_REPORT, "fields": ["bank_password"]})
    assert log.events == []


def test_at_least_one_field_is_required():
    tools, _, _ = make_session()
    with pytest.raises(ValueError):
        tools[ToolName.REQUEST_MORE_INFO].invoke({"claim_id": THEFT_CLAIM_WITHOUT_REPORT, "fields": []})


def test_agent_asks_for_the_missing_report_through_the_tool():
    tools, log, _ = make_session()
    model = ScriptedChatModel(replies=[
        tool_call_reply(ToolName.REQUEST_MORE_INFO, {"claim_id": THEFT_CLAIM_WITHOUT_REPORT, "fields": ["police_report_number"]}),
        AIMessage(content="Asked the customer to add the police report."),
    ])
    result = ask_agent(build_agent(model, list(tools.values())), "Theft claim without a report")
    output = json.loads(next(m.content for m in result["messages"] if isinstance(m, ToolMessage)))
    assert output["status"] == REQUESTED_STATUS and len(log.events) == 1
