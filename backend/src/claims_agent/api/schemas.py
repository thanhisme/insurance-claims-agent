"""Request and response shapes of the API."""
from typing import Optional

from pydantic import BaseModel, Field

from claims_agent.copilot.copilot_prompt import CopilotView

MAX_MESSAGE_CHARS = 2000  # one message to the agent; longer text is refused


class AccountOut(BaseModel):
    """A person who can sign in."""

    user_id: str
    full_name: str
    role: str


class ClaimDetailsOut(BaseModel):
    """What was submitted with a claim, shown when a person opens it."""

    policy_id: str
    incident_date: str
    reported_date: str
    repair_parts_amount: int
    repair_labor_amount: int
    repair_garage: str
    police_report_number: str
    third_party_involved: bool
    driver_license_valid_until: str
    driver_alcohol_involved: bool
    vehicle_used_for: str


class ClaimSummaryOut(BaseModel):
    """A claim as shown in a list."""

    claim_id: str
    incident_type: str
    description: str
    repair_quote_amount: int
    status: str
    can_run: bool
    can_reject_flagged: bool
    amount: Optional[int]
    details: ClaimDetailsOut


class TokenUseOut(BaseModel):
    """What one model call used."""

    input_tokens: int
    output_tokens: int


class ToolCallOut(BaseModel):
    """A tool call the agent made."""

    name: str
    arguments: dict
    output: str
    tokens: Optional[TokenUseOut] = None  # of the model call that asked for it


class ProposalOut(BaseModel):
    """A proposal waiting for a person."""

    claim_id: str
    decision: str
    payout: int
    approver_role: str
    primary_rule: str
    clause_refs: list[str]
    explanation: str
    submitted_by: str
    submitted_at: str


class TraceSummaryOut(BaseModel):
    """What one run cost in calls, tokens, time and money."""

    model_calls: int
    tool_calls: int
    blocked_calls: int
    input_tokens: int
    output_tokens: int
    seconds: Optional[float]  # None for a run read back later, its time is not stored
    cost_usd: Optional[float] = None  # None when the model has no known price


class ClauseOut(BaseModel):
    """A policy clause with its wording."""

    clause_id: str
    title: str
    text: str


class CitedClauseOut(ClauseOut):
    """A policy clause a proposal or an automatic approval rests on."""

    by_system: bool = False  # code added it from the rules it applied


class RetrievedClauseOut(ClauseOut):
    """A policy clause a search gave back, with what was searched for and how close it was."""

    query: str
    score: float


class EvidenceRecordOut(BaseModel):
    """The clauses one run on a claim retrieved and cited."""

    occurred_at: str
    actor: str
    kind: str
    retrieved_clauses: list[RetrievedClauseOut]
    cited_clauses: list[CitedClauseOut]


class RunResultOut(BaseModel):
    """What one agent run produced."""

    answer: str
    tool_calls: list[ToolCallOut]
    proposal: Optional[ProposalOut]
    stop_reason: Optional[str] = None  # the cap that ended the run, when one did
    trace: Optional[TraceSummaryOut] = None
    retrieved_clauses: list[RetrievedClauseOut] = []  # noted by code from the searches of this run, not from the answer
    cited_clauses: list[CitedClauseOut] = []
    answer_tokens: Optional[TokenUseOut] = None


class MessageIn(BaseModel):
    """What a person says to the agent about a claim."""

    text: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class ConversationEntryOut(BaseModel):
    """One line of a claim's saved conversation."""

    speaker: str
    text: str


class ApproveIn(BaseModel):
    """Body of an approval; leave `amount` out to approve the proposed amount, or set it to modify."""

    amount: Optional[int] = Field(default=None, ge=0)


class RejectIn(BaseModel):
    """Body of a rejection."""

    reason: str


class PaymentOut(BaseModel):
    """What happened when the approved amount was paid."""

    status: str
    amount: int
    message: str


class DecisionOut(BaseModel):
    """A person's decision; `payment` is set when the decision was an approval."""

    claim_id: str
    outcome: str
    reviewer_id: str
    approved_amount: int
    proposed_amount: int
    modified: bool
    reason: str
    decided_at: str
    payment: Optional[PaymentOut] = None


class EventOut(BaseModel):
    """One line of a claim's audit trail."""

    event_type: str
    actor: str
    occurred_at: str
    detail: str


class WaitingProposalOut(BaseModel):
    """A proposal in the person's queue."""

    claim_id: str
    decision: str
    payout: int
    approver_role: str
    waiting_seconds: int


class DayUsageOut(BaseModel):
    """What the model was used for on one day."""

    day: str
    runs: int
    model_calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: Optional[float]  # None when a run of the day used a model with no known price


class DashboardOut(BaseModel):
    """The figures of the operations dashboard, over the claims the caller may see."""

    status_counts: dict[str, int]
    decided: int
    auto_approved: int
    approved_by_person: int
    rejected: int
    modified_share: Optional[float]  # of the decisions made by people; None before any
    average_days_to_decision: Optional[float]  # past decisions of the sample data only
    guardrail_flags: int
    queue: list[WaitingProposalOut]
    blocked_actions: int
    usage_by_day: list[DayUsageOut]


class CopilotQuestionIn(BaseModel):
    """A question for the Q&A assistant, with what the person is looking at."""

    question: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    view: CopilotView
    claim_id: Optional[str] = None  # the claim open on the page


class ShownClaimsOut(BaseModel):
    """The claim list the assistant puts on the page."""

    status: Optional[str]
    fraud_flagged: bool
    claim_ids: list[str]


class CopilotReplyOut(BaseModel):
    """The assistant's answer."""

    answer: str
    shown_claims: Optional[ShownClaimsOut]
    tool_names: list[str]
    stop_reason: Optional[str]
    trace: Optional[TraceSummaryOut]


class MyClaimOut(BaseModel):
    """One claim as its customer sees it."""

    claim_id: str
    incident_date: str
    reported_date: str
    incident_type: str
    status: str
    paid_amount: Optional[int]


class MyClaimsOut(BaseModel):
    """A customer's own claims."""

    full_name: str
    claims: list[MyClaimOut]
