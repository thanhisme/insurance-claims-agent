"""Everything the API shares between requests."""
from dataclasses import dataclass
from typing import Callable

from claims_agent.accounts import Account
from claims_agent.claims.payment_service import PaymentService
from claims_agent.claims.review_service import ReviewService


@dataclass
class AppState:
    """The stores and services behind the API. Today all of it lives in memory, so a restart clears it.

    Args:
        repository: claim source (ClaimRepository, ClaimDirectory and ClaimWriter).
        audit_log: the audit trail (AuditLog).
        approval_queue: waiting proposals and decisions (ApprovalQueue).
        review_service: the reviewer side (ReviewService).
        payment_service: pays a claim after a person approves it (PaymentService).
        accounts: people who can sign in, by id (dict[str, Account]).
        model_factory: returns a chat model for one agent run (callable); replaced in tests by a fake.
        trace_callbacks: returns LangChain callbacks for one run (callable).
    """

    repository: object
    audit_log: object
    approval_queue: object
    review_service: ReviewService
    payment_service: PaymentService
    accounts: dict[str, Account]
    model_factory: Callable
    trace_callbacks: Callable
