"""One question to the Q&A assistant and what came of it."""
from dataclasses import dataclass

from langchain_core.messages import AIMessage

from claims_agent.agent.tool_agent import ask_agent, build_agent
from claims_agent.copilot.copilot_prompt import copilot_prompt
from claims_agent.copilot.copilot_tools import build_copilot_tools
from claims_agent.run_trace.recorder import RunRecorder


@dataclass(frozen=True)
class CopilotReply:
    """What the assistant gave back.

    Args:
        answer: its final text (str).
        shown: the claim list to put on the page (ShownClaims or None).
        tool_names: the tools it called, in order (tuple[str]).
        stop_reason: the cap that ended the run (StopReason), None when it finished by itself.
        trace: steps, time, tokens and cost of the run (RunTrace).
    """

    answer: str
    shown: object
    tool_names: tuple
    stop_reason: object
    trace: object


def ask_copilot(model, repository, approval_queue, audit_log, payment_ledger, review_service, usage_log, identity, now,
                question, view, claim_id=None, scanner=None, rails=None, limits=None, callbacks=()):
    """Answer one question with read-only tools. Nothing is kept between questions.

    Args:
        model: the chat model (BaseChatModel).
        repository: claim source (ClaimRepository that is also a ClaimDirectory).
        approval_queue: waiting proposals and decisions (ApprovalQueue).
        audit_log: the audit trail (AuditLog).
        payment_ledger: issued payments (PaymentLedger).
        review_service: finds the proposals the person may decide (ReviewService).
        usage_log: what earlier runs used (UsageLog).
        identity: the signed-in person, set by code (Identity).
        now: the current time as an ISO 8601 string (str).
        question: what the person asks (str, non-empty).
        view: the page the person is on (CopilotView).
        claim_id: the claim open on the page, already checked to be one the person may see (str or None).
        scanner: flags instructions and data requests in customer text (GuardrailScanner or None).
        rails: guardrail middleware for messages and answers (or None).
        limits: the caps of this run (RunLimits or None). None means the defaults.
        callbacks: LangChain callbacks such as trace handlers (sequence).
    Returns:
        CopilotReply: the answer and the claim list to show, if the assistant made one.
    """
    shown = []
    tools = build_copilot_tools(repository, approval_queue, audit_log, payment_ledger, review_service, usage_log, identity,
                                now, shown.append, scanner)
    agent = build_agent(model, tools, system_prompt=copilot_prompt(view, claim_id), limits=limits, rails=rails)
    recorder = RunRecorder()
    reply = ask_agent(agent, question, [*callbacks, recorder])
    tool_names = tuple(call["name"] for message in reply["run_messages"] if isinstance(message, AIMessage) for call in message.tool_calls)
    return CopilotReply(reply["answer"], shown[-1] if shown else None, tool_names, reply["stop_reason"], recorder.trace())
