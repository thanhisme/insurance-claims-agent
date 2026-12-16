"""The model is never given a way to pay."""
from pathlib import Path

from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.identity import Identity
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName
from claims_agent.tools.guarded_tools import build_guarded_tools

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"


def test_agent_tools_do_not_include_issue_payment_for_any_role():
    for role in (Role.JUNIOR, Role.SENIOR, Role.MANAGER, Role.SYSTEM):
        tools, _ = build_guarded_tools(CsvClaimRepository(DATA_DIR), InMemoryAuditLog(), InMemoryApprovalQueue(), Identity("X", role),
                                     PolicyClauses(DATA_DIR))
        assert ToolName.ISSUE_PAYMENT not in {tool.name for tool in tools}
