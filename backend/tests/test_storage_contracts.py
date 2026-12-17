"""Each store behaves the same in memory and in Postgres. The Postgres runs need SUPABASE_DB_URL and are skipped without it."""
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

from claims_agent.accounts import load_accounts
from claims_agent.agent.claim_session import ask_about_claim
from claims_agent.agent.conversation import ConversationEntry, Speaker, conversation_entries
from claims_agent.claims.approval_queue import ApprovalRequest
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.audit_log import AuditEvent, EventType
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.in_memory_fraud_flags import InMemoryFraudFlags
from claims_agent.claims.in_memory_payment_ledger import InMemoryPaymentLedger
from claims_agent.claims.payment_ledger import AlreadyPaidError, PaymentRecord
from claims_agent.claims.review_decision import ReviewDecision, ReviewOutcome
from claims_agent.llm.scripted_model import ScriptedChatModel
from claims_agent.roles import Role
from claims_agent.storage.database import Database
from claims_agent.storage.settings import ENV_DATABASE_URL
from claims_agent.storage.postgres_approval_queue import PostgresApprovalQueue
from claims_agent.storage.postgres_audit_log import PostgresAuditLog
from claims_agent.storage.postgres_fraud_flags import PostgresFraudFlags
from claims_agent.storage.postgres_payment_ledger import PostgresPaymentLedger
from claims_agent.run_trace.evidence import CitedClause, EvidenceRecord, RetrievedClause
from claims_agent.run_trace.in_memory_evidence_log import InMemoryEvidenceLog
from claims_agent.run_trace.in_memory_usage_log import InMemoryUsageLog
from claims_agent.run_trace.usage import RunKind, RunUsage
from claims_agent.storage.postgres_usage_log import PostgresUsageLog
from claims_agent.storage.postgres_evidence_log import PostgresEvidenceLog

BACKENDS = ["memory", "postgres"]
TIME = "2026-12-16T10:00:00"


def pick(request, memory_class, postgres_class):
    """Build the store for the backend a test is run with.

    Args:
        request: the pytest request of the fixture.
        memory_class: the in-memory implementation (class, no arguments).
        postgres_class: the Postgres implementation (class taking a Database).
    Returns:
        the store.
    """
    if request.param == "memory":
        return memory_class()
    return postgres_class(request.getfixturevalue("clean_database"))


@pytest.fixture(params=BACKENDS)
def audit_log(request):
    return pick(request, InMemoryAuditLog, PostgresAuditLog)


@pytest.fixture(params=BACKENDS)
def queue(request):
    return pick(request, InMemoryApprovalQueue, PostgresApprovalQueue)


@pytest.fixture(params=BACKENDS)
def ledger(request):
    return pick(request, InMemoryPaymentLedger, PostgresPaymentLedger)


@pytest.fixture(params=BACKENDS)
def usage_log(request):
    return pick(request, InMemoryUsageLog, PostgresUsageLog)


@pytest.fixture(params=BACKENDS)
def fraud_flags(request):
    return pick(request, InMemoryFraudFlags, PostgresFraudFlags)


def proposal(claim_id="CL-1002", payout=16_000_000):
    """A waiting proposal.

    Args:
        claim_id: the claim (str).
        payout: VND (int).
    Returns:
        ApprovalRequest: with two clause references.
    """
    return ApprovalRequest(claim_id, "NEEDS_ADJUSTER", payout, "junior", "R12b", ("DK-6.1", "DK-7.2"), "Valid claim.", "A01", TIME)


def decision(claim_id="CL-1002", outcome=ReviewOutcome.APPROVED, amount=16_000_000, reason=""):
    """A person's decision.

    Args:
        claim_id: the claim (str).
        outcome: approved or rejected (ReviewOutcome).
        amount: approved VND (int).
        reason: text (str).
    Returns:
        ReviewDecision: by A01, a junior.
    """
    return ReviewDecision(claim_id, outcome, "A01", Role.JUNIOR, amount, 16_000_000, reason, "2026-12-16T10:05:00")


# audit log

def test_audit_events_come_back_in_order_per_claim(audit_log):
    audit_log.record(AuditEvent("CL-1", EventType.SUBMITTED_FOR_APPROVAL, "A01", TIME, "first"))
    audit_log.record(AuditEvent("CL-2", EventType.FRAUD_FLAGGED, "A01", TIME, "other claim"))
    audit_log.record(AuditEvent("CL-1", EventType.HUMAN_DECISION, "A01", "2026-12-16T10:05:00", "second"))
    assert audit_log.events_for("CL-1") == [AuditEvent("CL-1", EventType.SUBMITTED_FOR_APPROVAL, "A01", TIME, "first"),
                                            AuditEvent("CL-1", EventType.HUMAN_DECISION, "A01", "2026-12-16T10:05:00", "second")]
    assert audit_log.events_for("CL-9") == []


def test_events_of_one_type_are_listed_over_all_claims(audit_log):
    for claim_id, kind in (("CL-2", EventType.GUARDRAIL_FLAGGED), ("CL-1", EventType.HUMAN_DECISION), ("CL-1", EventType.GUARDRAIL_FLAGGED)):
        audit_log.record(AuditEvent(claim_id, kind, "A01", TIME, "x"))
    assert [e.claim_id for e in audit_log.events_of_type(EventType.GUARDRAIL_FLAGGED)] == ["CL-2", "CL-1"]
    assert audit_log.events_of_type(EventType.WITHDRAWN) == []


# approval queue

def test_a_submitted_proposal_is_found_and_listed_in_submit_order(queue):
    queue.submit(proposal("CL-1003"))
    queue.submit(proposal("CL-1002"))
    assert queue.pending_for("CL-1002") == proposal("CL-1002")
    assert [p.claim_id for p in queue.all_pending()] == ["CL-1003", "CL-1002"]
    assert queue.pending_for("CL-1") is None


def test_a_second_proposal_on_the_same_claim_is_refused(queue):
    queue.submit(proposal())
    with pytest.raises(ValueError):
        queue.submit(proposal(payout=1))
    assert queue.pending_for("CL-1002").payout == 16_000_000


def test_resolving_removes_the_proposal_and_keeps_the_decision(queue):
    queue.submit(proposal())
    queue.resolve("CL-1002", decision())
    assert queue.pending_for("CL-1002") is None and queue.all_pending() == []
    assert queue.decision_for("CL-1002") == decision()


def test_resolving_twice_fails_the_second_time(queue):
    queue.submit(proposal())
    queue.resolve("CL-1002", decision())
    with pytest.raises(KeyError):
        queue.resolve("CL-1002", decision(amount=1))
    assert queue.decision_for("CL-1002").approved_amount == 16_000_000


def test_a_claim_without_a_decision_has_none(queue):
    assert queue.decision_for("CL-1002") is None


def test_the_latest_decision_of_a_claim_counts(queue):
    queue.submit(proposal())
    queue.resolve("CL-1002", decision(outcome=ReviewOutcome.REJECTED, amount=0, reason="Quote too high"))
    queue.submit(proposal())
    queue.resolve("CL-1002", decision(amount=12_000_000))
    assert queue.decision_for("CL-1002").outcome == ReviewOutcome.APPROVED and queue.decision_for("CL-1002").approved_amount == 12_000_000


def test_the_latest_decision_of_every_claim_comes_in_one_read(queue):
    assert queue.latest_decisions() == {}
    for claim_id, amount in (("CL-1002", 1), ("CL-1003", 2), ("CL-1002", 3)):
        queue.submit(proposal(claim_id))
        queue.resolve(claim_id, decision(claim_id, amount=amount))
    assert {claim: d.approved_amount for claim, d in queue.latest_decisions().items()} == {"CL-1002": 3, "CL-1003": 2}


# payment ledger

@pytest.fixture(params=BACKENDS)
def evidence_log(request):
    """An empty evidence log of each backend."""
    return pick(request, InMemoryEvidenceLog, PostgresEvidenceLog)


def test_evidence_comes_back_per_claim_in_order(evidence_log):
    found = RetrievedClause("DK-2.1", "Period", "Cover is in force.", "period", 0.5)
    first = EvidenceRecord("2026-12-16T09:00:00", "CL-1002", "A01", RunKind.CLAIM_RUN, (found,), (CitedClause("DK-6.1", "Formula", "Text."),))
    other = EvidenceRecord("2026-12-16T09:01:00", "CL-1009", "A03", RunKind.CLAIM_RUN, (), (CitedClause("DK-6.1", "Formula", "Text."),))
    second = EvidenceRecord("2026-12-16T09:02:00", "CL-1002", "A01", RunKind.CHAT, (found,), ())
    for record in (first, other, second):
        evidence_log.record(record)
    assert evidence_log.for_claim("CL-1002") == [first, second]
    assert evidence_log.for_claim("CL-9999") == []


def test_usage_records_come_back_as_they_were_written(usage_log):
    priced = RunUsage(TIME, RunKind.CLAIM_RUN, "CL-1002", "A01", 3, 900, 80, 0.00013, 1)
    unpriced = RunUsage("2026-12-16T10:05:00", RunKind.ASSISTANT, None, "A04", 2, 500, 40, None, 0)
    usage_log.record(priced)
    usage_log.record(unpriced)
    assert usage_log.all_usage() == [priced, unpriced]


def test_a_payment_is_stored_once(ledger):
    record = PaymentRecord("CL-1002", 16_000_000, "A01", "SYSTEM", TIME)
    ledger.issue(record)
    assert ledger.payment_for("CL-1002") == record and ledger.payment_for("CL-1") is None
    with pytest.raises(AlreadyPaidError):
        ledger.issue(PaymentRecord("CL-1002", 99, "A01", "SYSTEM", TIME))
    assert ledger.payment_for("CL-1002").amount == 16_000_000


def test_many_payments_at_once_pay_exactly_one(ledger):
    def attempt(_):
        """True when this attempt was the one that paid."""
        try:
            ledger.issue(PaymentRecord("CL-1002", 16_000_000, "A01", "SYSTEM", TIME))
            return True
        except AlreadyPaidError:
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(attempt, range(12))).count(True) == 1


def test_all_payments_come_in_claim_order(ledger):
    for claim_id in ("CL-2", "CL-1"):
        ledger.issue(PaymentRecord(claim_id, 5, "A01", "SYSTEM", TIME))
    assert [p.claim_id for p in ledger.all_payments()] == ["CL-1", "CL-2"]


# fraud flags

def test_flagging_is_remembered_and_repeating_it_changes_nothing(fraud_flags):
    assert not fraud_flags.is_flagged("CL-1061")
    fraud_flags.flag("CL-1061")
    fraud_flags.flag("CL-1061")
    assert fraud_flags.is_flagged("CL-1061") and not fraud_flags.is_flagged("CL-1")


def test_all_flagged_claims_come_in_one_read(fraud_flags):
    fraud_flags.flag("CL-1061")
    fraud_flags.flag("CL-1002")
    assert fraud_flags.flagged_ids() == {"CL-1061", "CL-1002"}


# state survives a restart (a new connection pool on the same schema)

def test_state_survives_a_new_connection_pool(clean_database):
    PostgresApprovalQueue(clean_database).submit(proposal())
    PostgresPaymentLedger(clean_database).issue(PaymentRecord("CL-1002", 16_000_000, "A01", "SYSTEM", TIME))
    PostgresFraudFlags(clean_database).flag("CL-1061")
    reopened = Database(os.environ[ENV_DATABASE_URL], clean_database.schema)
    try:
        assert PostgresApprovalQueue(reopened).pending_for("CL-1002") == proposal()
        assert PostgresPaymentLedger(reopened).payment_for("CL-1002").amount == 16_000_000
        assert PostgresFraudFlags(reopened).is_flagged("CL-1061")
    finally:
        reopened.close()


def test_a_claim_conversation_survives_a_new_connection_pool(clean_database):
    data_dir = Path(__file__).resolve().parents[2] / "data" / "csv"
    ask_about_claim(ScriptedChatModel(replies=[AIMessage(content="Noted.")]), CsvClaimRepository(data_dir), InMemoryAuditLog(),
                    InMemoryApprovalQueue(), load_accounts(data_dir)["A01"].identity, "CL-1002", "Remember this",
                    PolicyClauses(data_dir),
                    checkpointer=clean_database.checkpointer())
    reopened = Database(os.environ[ENV_DATABASE_URL], clean_database.schema)
    try:
        assert conversation_entries(reopened.checkpointer(), "CL-1002") == [ConversationEntry(Speaker.USER, "Remember this"),
                                                                           ConversationEntry(Speaker.AGENT, "Noted.")]
        assert conversation_entries(reopened.checkpointer(), "CL-1003") == []
    finally:
        reopened.close()


def test_a_decision_without_a_proposal_is_kept_once_and_never_beside_a_waiting_one(queue):
    closing = ReviewDecision("CL-1002", ReviewOutcome.FRAUD_REJECTED, "A03", Role.MANAGER, 0, 0, "Flagged", TIME)
    queue.submit(proposal())
    with pytest.raises(ValueError):
        queue.decide_without_proposal("CL-1002", closing)
    queue.resolve("CL-1002", ReviewDecision("CL-1002", ReviewOutcome.APPROVED, "A03", Role.MANAGER, 1, 1, "", TIME))
    queue.decide_without_proposal("CL-1002", closing)
    with pytest.raises(ValueError):
        queue.decide_without_proposal("CL-1002", closing)
    assert queue.decision_for("CL-1002") == closing and queue.latest_decisions()["CL-1002"] == closing
