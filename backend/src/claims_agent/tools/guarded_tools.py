"""All of the agent's tools wrapped by the policy gate, for one signed-in caller."""
from claims_agent.claims.validity import load_validity_checker
from claims_agent.gate.session_guard import SessionGuard
from claims_agent.gate.tool_groups import WRITE_TOOLS
from claims_agent.gate.tool_guard import guard_tool
from claims_agent.tools.auto_approve_claim import build_auto_approve_claim_tool
from claims_agent.tools.flag_fraud import build_flag_fraud_tool
from claims_agent.tools.get_adjustment_suggestion import build_get_adjustment_suggestion_tool
from claims_agent.tools.get_customer_profile import build_get_customer_profile_tool
from claims_agent.tools.read_tools import build_read_tools
from claims_agent.tools.request_more_info import build_request_more_info_tool
from claims_agent.tools.search_policy import build_search_policy_tool
from claims_agent.tools.submit_for_approval import build_submit_for_approval_tool


def build_guarded_tools(repository, audit_log, approval_queue, identity, policy, clause_index=None, habit_memory=None,
                        scanner=None, validity_checker=None, auto_payer=None, evidence=None, read_only=False):
    """Create the tools so that each call passes the gate first.

    Args:
        repository: source of claims, their assignment and fraud flag, and where the fraud flag is written (a ClaimRepository that is also a ClaimDirectory and a ClaimWriter).
        audit_log: where write tools record their events (AuditLog).
        approval_queue: where proposals wait for a person (ApprovalQueue).
        identity: the signed-in caller, set by code (Identity).
        policy: the clauses and rule links (PolicyClauses).
        clause_index: vector search over the clauses (ClauseIndex or None). None means the agent gets no search_policy tool.
        habit_memory: reviewer habits (HabitMemory or None). None means no get_adjustment_suggestion tool and no suggestion line.
        scanner: finds instructions and data requests in the customer's description (GuardrailScanner or None).
        validity_checker: applies the rules that say whether a claim can be paid (ValidityChecker or None). None loads the one
            from the keywords file, because these rules always apply.
        auto_payer: pays an approved claim through the gate (callable taking a claim id, such as PaymentService.pay_approved) or None.
            None means the agent gets no auto_approve_claim tool.
        evidence: collects what the tools look up and cite in this run (RunEvidence or None).
        read_only: True leaves out every tool that writes, for a claim that is closed or waits for a person (bool).
    Returns:
        tuple[list[StructuredTool], SessionGuard]: the guarded tools and the guard that holds this session's state.
    """
    guard = SessionGuard(identity, repository, approval_queue)
    validity_checker = validity_checker or load_validity_checker()
    tools = [*build_read_tools(repository, scanner, validity_checker), build_get_customer_profile_tool(repository), build_request_more_info_tool(audit_log, identity),
             build_flag_fraud_tool(repository, repository, audit_log, identity, fraud_facts=repository),
             build_submit_for_approval_tool(repository, approval_queue, audit_log, identity, policy, habit_memory, scanner,
                                            validity_checker=validity_checker, evidence=evidence)]
    if auto_payer is not None:
        tools.append(build_auto_approve_claim_tool(repository, approval_queue, audit_log, identity, policy, validity_checker, auto_payer, scanner, evidence=evidence))
    if habit_memory is not None:
        tools.append(build_get_adjustment_suggestion_tool(habit_memory, repository))
    if clause_index is not None:
        tools.append(build_search_policy_tool(clause_index, evidence))
    if read_only:
        tools = [tool for tool in tools if tool.name not in WRITE_TOOLS]
    return [guard_tool(tool, guard) for tool in tools], guard
