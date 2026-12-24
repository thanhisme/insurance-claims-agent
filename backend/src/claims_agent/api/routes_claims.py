"""Routes about claims: list, run the agent, read the audit trail."""
from dataclasses import asdict
from typing import Optional

from fastapi import APIRouter, Depends

from claims_agent.api.access import require_claim_access
from claims_agent.api.auth import current_account, get_state
from claims_agent.api.converters import cited_clauses_out, evidence_record_out, proposal_out, retrieved_clauses_out
from claims_agent.api.run_rules import claim_is_open, require_open_claim
from claims_agent.api.schemas import ClaimDetailsOut, ClaimSummaryOut, ConversationEntryOut, EventOut, EvidenceRecordOut, MessageIn, RunResultOut, TokenUseOut, ToolCallOut, TraceSummaryOut
from claims_agent.agent.claim_session import ask_about_claim, run_claim_agent
from claims_agent.agent.conversation import conversation_entries
from claims_agent.agent.saved_run import last_run
from claims_agent.dashboard.work_queue import work_queue
from claims_agent.run_trace.evidence_recording import recording_evidence
from claims_agent.run_trace.usage import RunKind
from claims_agent.run_trace.usage_recording import recording_usage

router = APIRouter()


@router.get("/claims", response_model=list[ClaimSummaryOut])
def list_claims(account=Depends(current_account), state=Depends(get_state)):
    """List the claims this person may see, each with where it stands now."""
    rows = work_queue(state.repository, state.approval_queue, state.payment_service.ledger, account.identity)
    return [ClaimSummaryOut(claim_id=row.claim["claim_id"], incident_type=row.claim["incident_type"],
                            description=row.claim["description"], repair_quote_amount=int(row.claim["repair_quote_amount"]),
                            status=str(row.status), can_run=row.can_run, amount=row.amount,
                            can_reject_flagged=row.can_reject_flagged,
                            details=ClaimDetailsOut.model_validate(row.claim))  # takes the fields it names, ignores the rest
            for row in rows]


@router.post("/claims/{claim_id}/run-agent", response_model=RunResultOut)
def run_agent(claim_id: str, account=Depends(current_account), state=Depends(get_state)):
    """Let the agent handle the claim for this person. May take several seconds because it calls the model."""
    require_claim_access(state, account, claim_id)
    return run_result_out(state, claim_id, run_agent_on_claim(state, account, claim_id))


def run_agent_on_claim(state, account, claim_id, extra_callbacks=()):
    """Run the agent on a claim the caller was already allowed to see, one run per claim at a time.

    Args:
        state: the shared state (AppState).
        account: who is asking (Account).
        claim_id: the claim to handle (str).
        extra_callbacks: LangChain callbacks added to the trace handlers for this run (sequence).
    Returns:
        ClaimRunResult: what the run produced.
    Raises:
        HTTPException: 409 when the claim is closed or waits for a person.
    """
    with state.claim_locks.lock_for(claim_id), recording_usage(state.usage_log, RunKind.CLAIM_RUN, account.identity.user_id,
                                                              claim_id) as usage, recording_evidence(
            state.evidence_log, state.policy, RunKind.CLAIM_RUN, account.identity.user_id, claim_id) as evidence:
        require_open_claim(state, claim_id)  # inside the lock, so a second click cannot slip past the first run
        return run_claim_agent(state.model_factory(), state.repository, state.audit_log, state.approval_queue,
                               account.identity, claim_id, state.policy, state.clause_index,
                               [*state.trace_callbacks(), usage, *extra_callbacks], state.run_limits, state.checkpointer,
                               state.habit_memory, state.scanner, state.rails, state.payment_service.pay_approved, evidence)


@router.post("/claims/{claim_id}/messages", response_model=RunResultOut)
def send_message(claim_id: str, body: MessageIn, account=Depends(current_account), state=Depends(get_state)):
    """Say something to the agent in the conversation of this claim, for example "what is missing in this claim?".

    On a claim that is closed or waits for a person the agent can only look and answer; it has no tool that writes.
    """
    require_claim_access(state, account, claim_id)
    with state.claim_locks.lock_for(claim_id), recording_usage(state.usage_log, RunKind.CHAT, account.identity.user_id,
                                                              claim_id) as usage, recording_evidence(
            state.evidence_log, state.policy, RunKind.CHAT, account.identity.user_id, claim_id) as evidence:
        result = ask_about_claim(state.model_factory(), state.repository, state.audit_log, state.approval_queue,
                                 account.identity, claim_id, body.text, state.policy, state.clause_index,
                                 [*state.trace_callbacks(), usage],
                                 state.run_limits, state.checkpointer, state.habit_memory, state.scanner, state.rails,
                                 state.payment_service.pay_approved, evidence, read_only=not claim_is_open(state, claim_id))
    return run_result_out(state, claim_id, result)


@router.get("/claims/{claim_id}/last-run", response_model=Optional[RunResultOut])
def claim_last_run(claim_id: str, account=Depends(current_account), state=Depends(get_state)):
    """Show the last run on a claim again after a reload, without calling the model; null when it was never run.

    The clauses of the run are read from /claims/{claim_id}/evidence, so their lists are empty here.
    """
    require_claim_access(state, account, claim_id)
    result = last_run(state.checkpointer, claim_id)
    if result is None:
        return None
    out = run_result_out(state, claim_id, result)
    records = [u for u in state.usage_log.all_usage() if u.claim_id == claim_id and u.kind in (RunKind.CLAIM_RUN, RunKind.CHAT)]
    if records:
        usage = records[-1]
        out.trace = TraceSummaryOut(model_calls=usage.model_calls, tool_calls=len(result.tool_calls),
                                    blocked_calls=usage.blocked_calls, input_tokens=usage.input_tokens,
                                    output_tokens=usage.output_tokens, seconds=None, cost_usd=usage.cost_usd)
    return out


@router.get("/claims/{claim_id}/conversation", response_model=list[ConversationEntryOut])
def claim_conversation(claim_id: str, account=Depends(current_account), state=Depends(get_state)):
    """Show what was said so far in the conversation of a claim this person may see, so a reloaded page can continue."""
    require_claim_access(state, account, claim_id)
    return [ConversationEntryOut(speaker=str(e.speaker), text=e.text) for e in conversation_entries(state.checkpointer, claim_id)]


def run_result_out(state, claim_id, result):
    """Shape an agent run for the API.

    Args:
        state: the shared state (AppState).
        claim_id: the claim the run was about (str).
        result: what the run produced (ClaimRunResult).
    Returns:
        RunResultOut: the answer, the tool calls of this run, the clauses retrieved and cited, the waiting proposal if
        any, and the stop reason.
    """
    return RunResultOut(answer=result.answer, proposal=proposal_out(state.approval_queue.pending_for(claim_id)),
                        stop_reason=result.stop_reason, trace=trace_summary_out(result.trace),
                        retrieved_clauses=retrieved_clauses_out(result.evidence),
                        cited_clauses=cited_clauses_out(state.policy, result.evidence),
                        tool_calls=[ToolCallOut(name=str(c.name), arguments=c.arguments, output=c.output, tokens=token_use_out(c.tokens))
                                    for c in result.tool_calls],
                        answer_tokens=token_use_out(result.answer_tokens))


def token_use_out(tokens):
    """Shape the token counts of one model call.

    Args:
        tokens: the counts (TokenUse) or None.
    Returns:
        TokenUseOut or None.
    """
    return None if tokens is None else TokenUseOut(**asdict(tokens))


def trace_summary_out(trace):
    """Shape a run trace for the API.

    Args:
        trace: the recorded run (RunTrace) or None.
    Returns:
        TraceSummaryOut or None: totals of the run, None when nothing was recorded.
    """
    if trace is None:
        return None
    return TraceSummaryOut(model_calls=trace.model_calls, tool_calls=trace.tool_calls, blocked_calls=trace.blocked_calls,
                           input_tokens=trace.input_tokens, output_tokens=trace.output_tokens, seconds=round(trace.seconds, 3),
                           cost_usd=trace.cost_usd)


@router.get("/claims/{claim_id}/events", response_model=list[EventOut])
def claim_events(claim_id: str, account=Depends(current_account), state=Depends(get_state)):
    """Show the audit trail of a claim this person may see."""
    require_claim_access(state, account, claim_id)
    return [EventOut(event_type=str(e.event_type), actor=e.actor, occurred_at=e.occurred_at, detail=e.detail)
            for e in state.audit_log.events_for(claim_id)]


@router.get("/claims/{claim_id}/evidence", response_model=list[EvidenceRecordOut])
def claim_evidence(claim_id: str, account=Depends(current_account), state=Depends(get_state)):
    """Show which policy clauses each run on a claim retrieved and cited, oldest first."""
    require_claim_access(state, account, claim_id)
    return [evidence_record_out(record) for record in state.evidence_log.for_claim(claim_id)]
