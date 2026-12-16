"""Read tools wrapped by the policy gate, for one signed-in caller."""
from claims_agent.gate.session_guard import SessionGuard
from claims_agent.gate.tool_guard import guard_tool
from claims_agent.tools.read_tools import build_read_tools


def build_guarded_read_tools(repository, identity):
    """Create the read tools so that each call passes the gate first.

    Args:
        repository: source of claims, and of each claim's assignment and fraud flag (a ClaimRepository that is also a ClaimDirectory).
        identity: the signed-in caller, set by code (Identity).
    Returns:
        tuple[list[StructuredTool], SessionGuard]: the guarded tools and the guard that holds this session's state.
    """
    guard = SessionGuard(identity, repository)
    return [guard_tool(tool, guard) for tool in build_read_tools(repository)], guard
