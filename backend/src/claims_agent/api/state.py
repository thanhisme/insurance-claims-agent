"""Everything the API shares between requests."""
from dataclasses import dataclass
from dataclasses import field
from typing import Callable

from claims_agent.accounts import Account
from claims_agent.agent.conversation import ClaimLocks
from claims_agent.agent.run_limits import RunLimits
from claims_agent.claims.payment_service import PaymentService
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.review_service import ReviewService
from claims_agent.run_trace.in_memory_evidence_log import InMemoryEvidenceLog
from claims_agent.run_trace.in_memory_usage_log import InMemoryUsageLog


@dataclass
class AppState:
    """The stores and services behind the API. In memory they are lost on restart; on Postgres they survive it.

    Args:
        repository: claim source (ClaimRepository, ClaimDirectory and ClaimWriter).
        audit_log: the audit trail (AuditLog).
        approval_queue: waiting proposals and decisions (ApprovalQueue).
        review_service: the reviewer side (ReviewService).
        payment_service: pays a claim after a person approves it (PaymentService).
        accounts: people who can sign in, by id (dict[str, Account]).
        model_factory: returns a chat model for one agent run (callable); replaced in tests by a fake.
        trace_callbacks: returns LangChain callbacks for one run (callable).
        checkpointer: where each claim's conversation is saved (LangGraph saver); None keeps nothing between messages.
        claim_locks: makes requests on one claim run one after the other (ClaimLocks).
        policy: the clauses and rule links (PolicyClauses).
        clause_index: vector search over the clauses (ClauseIndex), None when the search is turned off.
        habit_memory: reviewer habits (HabitMemory), None when memory is off.
        scanner: flags instructions and data requests in customer text (GuardrailScanner), None to skip it.
        rails: guardrail middleware for messages and answers, None to skip it.
        run_limits: the caps of one agent run (RunLimits).
        usage_log: what each run used, for the dashboard (UsageLog).
        evidence_log: the clauses each claim run relied on (EvidenceLog).
        database: the Postgres pool to close on shutdown (Database), None when everything is in memory.
        token_verifier: checks access tokens (SupabaseTokenVerifier); None trusts the account header, for development.
    """

    repository: object
    audit_log: object
    approval_queue: object
    review_service: ReviewService
    payment_service: PaymentService
    accounts: dict[str, Account]
    model_factory: Callable
    trace_callbacks: Callable
    policy: PolicyClauses = None
    clause_index: object = None
    habit_memory: object = None
    scanner: object = None
    rails: object = None
    run_limits: RunLimits = field(default_factory=RunLimits)
    checkpointer: object = None
    claim_locks: ClaimLocks = field(default_factory=ClaimLocks)
    database: object = None
    usage_log: object = field(default_factory=InMemoryUsageLog)
    token_verifier: object = None
    evidence_log: object = field(default_factory=InMemoryEvidenceLog)
