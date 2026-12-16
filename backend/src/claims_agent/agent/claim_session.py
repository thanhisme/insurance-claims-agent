"""One run of the agent on one claim, for one signed-in person."""
from dataclasses import dataclass, field

from langchain_core.messages import AIMessage, ToolMessage

from claims_agent.agent.conversation import thread_id_for_claim
from claims_agent.run_trace.evidence import RunEvidence
from claims_agent.run_trace.recorder import RunRecorder
from claims_agent.agent.tool_agent import ask_agent, build_agent
from claims_agent.agent.prompts import HANDLE_CLAIM_REQUEST
from claims_agent.tools.guarded_tools import build_guarded_tools


@dataclass(frozen=True)
class ToolCallRecord:
    """A tool call the agent made, for showing what it did.

    Args:
        name: the tool's name (str).
        arguments: what the model passed (dict).
        output: what the tool gave back, possibly a BLOCKED text (str).
    """

    name: str
    arguments: dict
    output: str


@dataclass(frozen=True)
class ClaimRunResult:
    """What one agent run produced.

    Args:
        answer: the agent's final text (str).
        tool_calls: the tools it called, in order (list[ToolCallRecord]).
        stop_reason: the cap that ended the run (StopReason), None when the agent finished by itself.
        trace: the steps, time, tokens and cost of the run (RunTrace), None when not recorded.
        evidence: the policy clauses this run retrieved and cited (RunEvidence).
    """

    answer: str
    tool_calls: list
    stop_reason: object = None
    trace: object = None
    evidence: RunEvidence = field(default_factory=RunEvidence)


def run_claim_agent(model, repository, audit_log, approval_queue, identity, claim_id, policy, clause_index=None, callbacks=(),
                    limits=None, checkpointer=None, habit_memory=None,
                    scanner=None, rails=None, auto_payer=None, evidence=None):
    """Let the agent handle one claim; every tool call passes the gate for this person.

    The conversation is saved under the claim's thread when a checkpointer is given.

    Args:
        model: the chat model (BaseChatModel).
        repository: claim source (ClaimRepository that is also a ClaimDirectory and ClaimWriter).
        audit_log: where write tools record events (AuditLog).
        approval_queue: where the proposal waits (ApprovalQueue).
        identity: the signed-in person, set by code (Identity).
        claim_id: the claim to handle, for example "CL-1002" (str).
        policy: the clauses and rule links (PolicyClauses).
        clause_index: vector search over the clauses (ClauseIndex or None).
        callbacks: LangChain callbacks such as trace handlers (sequence).
        limits: the caps of this run (RunLimits or None). None means the defaults.
        checkpointer: where the claim's conversation is saved (LangGraph saver or None).
        habit_memory: reviewer habits (HabitMemory or None).
        scanner: flags instructions and data requests in the customer's description (GuardrailScanner or None).
        rails: guardrail middleware for messages and answers (or None).
        auto_payer: pays an approved claim (callable taking a claim id) or None. None means the agent cannot approve a claim by itself.
        evidence: collects the clauses retrieved and cited (RunEvidence or None). Pass one to keep what was noted when the run fails.
    Returns:
        ClaimRunResult: the final answer, the tool calls and, if a cap ended the run, which one.
    """
    return ask_about_claim(model, repository, audit_log, approval_queue, identity, claim_id,
                           HANDLE_CLAIM_REQUEST.format(claim_id=claim_id), policy, clause_index, callbacks, limits,
                           checkpointer, habit_memory, scanner, rails, auto_payer, evidence)


def ask_about_claim(model, repository, audit_log, approval_queue, identity, claim_id, question, policy, clause_index=None,
                    callbacks=(), limits=None, checkpointer=None, habit_memory=None,
                    scanner=None, rails=None, auto_payer=None, evidence=None):
    """Put a message to the agent in the conversation of one claim; every tool call passes the gate for this person.

    Args:
        model: the chat model (BaseChatModel).
        repository: claim source (ClaimRepository that is also a ClaimDirectory and ClaimWriter).
        audit_log: where write tools record events (AuditLog).
        approval_queue: where the proposal waits (ApprovalQueue).
        identity: the signed-in person, set by code (Identity).
        claim_id: the claim this conversation is about, for example "CL-1002" (str).
        question: what the person says (str, non-empty).
        policy: the clauses and rule links (PolicyClauses).
        clause_index: vector search over the clauses (ClauseIndex or None). None means no search_policy tool.
        callbacks: LangChain callbacks such as trace handlers (sequence).
        limits: the caps of this run (RunLimits or None). None means the defaults.
        checkpointer: where the claim's conversation is saved (LangGraph saver or None). None keeps nothing.
        habit_memory: reviewer habits (HabitMemory or None). None means no suggestions.
        scanner: flags instructions and data requests in the customer's description (GuardrailScanner or None).
        rails: guardrail middleware for messages and answers (or None).
        auto_payer: pays an approved claim (callable taking a claim id) or None. None means the agent cannot approve a claim by itself.
        evidence: collects the clauses retrieved and cited (RunEvidence or None). Pass one to keep what was noted when the run fails.
    Returns:
        ClaimRunResult: the answer, the tool calls of this message only, which cap ended the run if one did, and its trace.
    """
    evidence = RunEvidence() if evidence is None else evidence
    tools, _ = build_guarded_tools(repository, audit_log, approval_queue, identity, policy, clause_index, habit_memory,
                                  scanner, auto_payer=auto_payer, evidence=evidence)
    agent = build_agent(model, tools, limits=limits, checkpointer=checkpointer, rails=rails)
    thread_id = thread_id_for_claim(claim_id) if checkpointer is not None else None
    recorder = RunRecorder()
    reply = ask_agent(agent, question, [*callbacks, recorder], thread_id)
    return ClaimRunResult(reply["answer"], _tool_call_records(reply["run_messages"]), reply["stop_reason"], recorder.trace(), evidence)


def _tool_call_records(messages):
    """Pair each tool call with its result.

    Args:
        messages: the whole conversation (list[BaseMessage]).
    Returns:
        list[ToolCallRecord]: one per tool call, in order.
    """
    outputs = {m.tool_call_id: str(m.content) for m in messages if isinstance(m, ToolMessage)}
    return [ToolCallRecord(call["name"], call["args"], outputs.get(call["id"], ""))
            for m in messages if isinstance(m, AIMessage) for call in m.tool_calls]
