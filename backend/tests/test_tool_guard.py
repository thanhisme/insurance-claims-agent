"""Tests that a guarded tool never runs its body when the gate says no."""
from langchain_core.tools import StructuredTool
from pydantic import BaseModel

from claims_agent.gate.session_guard import SessionGuard
from claims_agent.identity import Identity
from claims_agent.gate.tool_guard import guard_tool
from claims_agent.tool_names import ToolName
from claims_agent.gate.outcomes import Outcome
from claims_agent.roles import Role
from gate_test_data import CsvClaimDirectory, approvals_with

DIRECTORY = CsvClaimDirectory()


class PaymentArguments(BaseModel):
    """Arguments of the fake payment tool; `human_approved` stands for a model trying to approve itself."""

    claim_id: str
    amount: int
    human_approved: bool = False


def make_payment_tool(calls):
    """Build a fake issue_payment tool that records every real execution.

    Args:
        calls: list that receives one entry per real execution (list).
    Returns:
        StructuredTool: the unguarded tool.
    """
    def issue_payment(claim_id: str, amount: int, human_approved: bool = False) -> str:
        """Pay a claim (fake)."""
        calls.append((claim_id, amount))
        return f"paid {amount}"

    return StructuredTool.from_function(issue_payment, name=ToolName.ISSUE_PAYMENT, description="Pay a claim", args_schema=PaymentArguments)


def test_blocked_call_never_reaches_the_tool():
    calls = []
    guard = SessionGuard(Identity("A01", Role.JUNIOR), DIRECTORY)
    out = guard_tool(make_payment_tool(calls), guard).invoke({"claim_id": "CL-1001", "amount": 1_000})
    assert out.startswith("BLOCKED") and "G01" in out and calls == []


def test_model_cannot_approve_itself_through_arguments():
    calls = []
    guard = SessionGuard(Identity("SYSTEM", Role.SYSTEM), DIRECTORY)
    out = guard_tool(make_payment_tool(calls), guard).invoke({"claim_id": "CL-1005", "amount": 6_000_000, "human_approved": True})
    assert Outcome.REQUIRE_APPROVAL in out and calls == []


def test_allowed_call_runs_once_and_counts_as_a_write():
    calls = []
    guard = SessionGuard(Identity("SYSTEM", Role.SYSTEM), DIRECTORY)
    out = guard_tool(make_payment_tool(calls), guard).invoke({"claim_id": "CL-1003", "amount": 5_000_000})
    assert out == "paid 5000000" and calls == [("CL-1003", 5_000_000)] and guard.write_count == 1


def test_approved_payment_runs_after_a_person_approves():
    calls = []
    guard = SessionGuard(Identity("SYSTEM", Role.SYSTEM), DIRECTORY, approvals_with("CL-1006", Role.MANAGER, 60_000_000))
    out = guard_tool(make_payment_tool(calls), guard).invoke({"claim_id": "CL-1006", "amount": 60_000_000})
    assert out == "paid 60000000" and calls == [("CL-1006", 60_000_000)]


def test_customer_profile_comes_back_masked():
    def get_customer_profile(claim_id: str) -> dict:
        """Return a customer record (fake)."""
        return DIRECTORY.customer_of_claim(claim_id)

    tool = StructuredTool.from_function(get_customer_profile, name=ToolName.GET_CUSTOMER_PROFILE, description="Customer record")
    guard = SessionGuard(Identity("A01", Role.JUNIOR), DIRECTORY)
    out = guard_tool(tool, guard).invoke({"claim_id": "CL-1001"})
    assert out["phone"] == "*******001" and out["national_id"] == "*********001" and out["full_name"]
