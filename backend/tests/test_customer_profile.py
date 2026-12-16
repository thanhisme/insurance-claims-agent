"""get_customer_profile: the customer comes from the claim, personal data is masked, and the history is counted from the records."""
import json
from pathlib import Path

from langchain_core.messages import AIMessage, ToolMessage

from claims_agent.agent.tool_agent import ask_agent, build_agent
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.customer_profile import RECENT_CLAIMS_SHOWN
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.identity import Identity
from claims_agent.llm.scripted_model import ScriptedChatModel, tool_call_reply
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName
from claims_agent.tools.get_customer_profile import CLAIM_NOT_FOUND_MESSAGE, build_get_customer_profile_tool
from claims_agent.tools.guarded_tools import build_guarded_tools

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
REPOSITORY = CsvClaimRepository(DATA_DIR)
CLAIM = "CL-1002"  # customer C01, assigned to A01
MANY_PAID_CLAIM = "CL-1076"  # the customer with at least 3 paid claims


def guarded(account_id="A01", role=Role.JUNIOR):
    """The guarded tools of one person, by name.

    Args:
        account_id: the signed-in account (str).
        role: the account's role (Role).
    Returns:
        dict: tools by name.
    """
    tools, _ = build_guarded_tools(REPOSITORY, InMemoryAuditLog(), InMemoryApprovalQueue(), Identity(account_id, role), PolicyClauses(DATA_DIR))
    return {tool.name: tool for tool in tools}


def test_phone_and_national_id_are_masked_even_without_the_gate():
    profile = build_get_customer_profile_tool(REPOSITORY).invoke({"claim_id": CLAIM})
    assert profile["phone"] == "*******001" and profile["national_id"] == "*********001" and profile["full_name"] == "Nguyen Van An"


def test_the_model_never_sees_the_raw_numbers():
    model = ScriptedChatModel(replies=[tool_call_reply(ToolName.GET_CUSTOMER_PROFILE, {"claim_id": CLAIM}), AIMessage(content="Done.")])
    result = ask_agent(build_agent(model, list(guarded().values())), "Who is the customer of CL-1002?")
    seen = next(m.content for m in result["messages"] if isinstance(m, ToolMessage))
    assert "0900000001" not in seen and "000000000001" not in seen and json.loads(seen)["phone"].endswith("001")


def test_the_history_counts_the_customers_other_claims_and_lists_the_latest_first():
    profile = build_get_customer_profile_tool(REPOSITORY).invoke({"claim_id": MANY_PAID_CLAIM})
    assert profile["paid_claims"] >= 3 and profile["total_claims"] >= profile["paid_claims"] and profile["total_paid"] > 0
    dates = [c["incident_date"] for c in profile["recent_claims"]]
    assert dates == sorted(dates, reverse=True) and len(dates) <= RECENT_CLAIMS_SHOWN
    assert MANY_PAID_CLAIM not in [c["claim_id"] for c in profile["recent_claims"]]


def test_another_adjusters_claim_is_blocked_so_their_customer_cannot_be_looked_up():
    assert guarded("A04")[ToolName.GET_CUSTOMER_PROFILE].invoke({"claim_id": CLAIM}).startswith("BLOCKED")


def test_an_unknown_claim_comes_back_as_a_message():
    assert build_get_customer_profile_tool(REPOSITORY).invoke({"claim_id": "CL-9999"}) == CLAIM_NOT_FOUND_MESSAGE


def test_the_tool_takes_a_claim_and_not_a_customer():
    assert list(build_get_customer_profile_tool(REPOSITORY).args_schema.model_fields) == ["claim_id"]
