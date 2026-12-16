"""All of the agent's tools wrapped by the policy gate, for one signed-in caller."""
from claims_agent.gate.session_guard import SessionGuard
from claims_agent.gate.tool_guard import guard_tool
from claims_agent.tools.read_tools import build_read_tools
from claims_agent.tools.write_tools import build_request_more_info_tool


def build_guarded_tools(repository, audit_log, identity):
    """Create the tools so that each call passes the gate first.

    Args:
        repository: source of claims, and of each claim's assignment and fraud flag (a ClaimRepository that is also a ClaimDirectory).
        audit_log: where write tools record their events (AuditLog).
        identity: the signed-in caller, set by code (Identity).
    Returns:
        tuple[list[StructuredTool], SessionGuard]: the guarded tools and the guard that holds this session's state.
    """
    guard = SessionGuard(identity, repository)
    tools = [*build_read_tools(repository), build_request_more_info_tool(audit_log, identity)]
    return [guard_tool(tool, guard) for tool in tools], guard
