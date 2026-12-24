"""Two copies of the app on one Postgres, as when the hosting service starts a second copy. Each copy has its own locks, so only
the database can keep the claim consistent. Needs SUPABASE_DB_URL (a throw-away database).

Both copies are made to read the claim before either one writes, so the race happens every time and not by luck.
"""
import os
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from claims_agent.accounts import load_accounts
from claims_agent.api.app import create_app
from claims_agent.api.state import AppState
from claims_agent.claims.audit_log import EventType
from claims_agent.claims.payment_service import PaymentService
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.review_service import ReviewService
from claims_agent.llm.scripted_model import ScriptedChatModel
from claims_agent.storage.settings import ENV_DATABASE_URL, StorageBackend, StorageSettings
from claims_agent.storage.stores import build_stores
from test_api import CLAIM, JUNIOR_OWNER, MANAGER, agent_replies, as_account

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
RACE_WAIT_SECONDS = 10  # a request that never arrives must not hang the test run
REQUEST_TIMEOUT_SECONDS = 30
PROPOSED_AMOUNT = 16_000_000  # what agent_replies() proposes for CL-1002


class MeetingPoint:
    """Makes two callers wait for each other before going on.

    Args:
        parties: how many callers must arrive (int >= 2).
    """

    def __init__(self, parties):
        self._barrier = threading.Barrier(parties, timeout=RACE_WAIT_SECONDS)
        self.met = False  # True once every caller arrived together

    def wait(self):
        """Block until every caller has arrived; give up quietly after RACE_WAIT_SECONDS so the test fails on `met`."""
        try:
            self._barrier.wait()
            self.met = True
        except threading.BrokenBarrierError:
            pass


class PausingQueue:
    """An approval queue that, once armed, makes the callers of one method meet before it runs (one time).

    Args:
        inner: the real queue (ApprovalQueue).
    """

    def __init__(self, inner):
        self._inner = inner
        self._method = None
        self._meeting = None

    def arm(self, method, meeting):
        """Make the next call of a method wait for the other copy.

        Args:
            method: the method to pause on, for example "pending_for" (str).
            meeting: where the copies meet (MeetingPoint).
        """
        self._method, self._meeting = method, meeting

    def __getattr__(self, name):
        """Give the inner queue's methods, with the armed one waiting first."""
        attribute = getattr(self._inner, name)
        if name != self._method:
            return attribute

        def paused(*arguments, **keywords):
            """Wait for the other copy, then call the real method."""
            meeting, self._method = self._meeting, None
            meeting.wait()
            return attribute(*arguments, **keywords)
        return paused


def start_instance(settings):
    """Start one copy of the app on the database, with its own pool, locks and services.

    Args:
        settings: where the data lives (StorageSettings).
    Returns:
        tuple: (TestClient that answers 500 instead of raising, the copy's stores, its pausable queue).
    """
    stores = build_stores(settings, DATA_DIR)
    queue = PausingQueue(stores.approval_queue)
    state = AppState(repository=stores.repository, audit_log=stores.audit_log, approval_queue=queue,
                     review_service=ReviewService(queue, stores.audit_log, stores.repository),
                     payment_service=PaymentService(stores.repository, queue, stores.payment_ledger, stores.audit_log),
                     accounts=load_accounts(DATA_DIR), policy=PolicyClauses(DATA_DIR),
                     model_factory=lambda: ScriptedChatModel(replies=agent_replies()), trace_callbacks=lambda: [],
                     checkpointer=stores.checkpointer, database=stores.database)
    return TestClient(create_app(state), raise_server_exceptions=False), stores, queue


@pytest.fixture
def copies(database):
    """Two copies of the app on a schema that only this test uses; the schema is dropped afterwards.

    Returns:
        Copies: the two clients, the stores to read the result from, and the queues to arm.
    """
    settings = StorageSettings(StorageBackend.POSTGRES, os.environ[ENV_DATABASE_URL], f"test_{uuid.uuid4().hex[:8]}")
    first, first_stores, first_queue = start_instance(settings)
    second, second_stores, second_queue = start_instance(settings)
    yield Copies(first, second, first_stores, first_queue, second_queue)
    first_stores.database.drop_schema()
    first_stores.database.close()
    second_stores.database.close()


@dataclass
class Copies:
    """Two running copies of the app that share one schema.

    Args:
        first: client of the first copy (TestClient).
        second: client of the second copy (TestClient).
        stores: the first copy's stores, to read the shared data from (Stores).
        first_queue: the first copy's approval queue (PausingQueue).
        second_queue: the second copy's approval queue (PausingQueue).
    """

    first: object
    second: object
    stores: object
    first_queue: object
    second_queue: object

    def arm_both(self, method):
        """Make both copies wait for each other on their next call of a method.

        Args:
            method: for example "pending_for" (str).
        Returns:
            MeetingPoint: tells afterwards whether both really met.
        """
        meeting = MeetingPoint(2)
        self.first_queue.arm(method, meeting)
        self.second_queue.arm(method, meeting)
        return meeting


def race(*requests):
    """Send requests at the same moment, each from its own thread.

    Args:
        *requests: callables that return an HTTP response.
    Returns:
        list: the responses, in the order of the requests.
    """
    responses = [None] * len(requests)

    def send(position, request):
        """Run one request and keep its response."""
        responses[position] = request()

    threads = [threading.Thread(target=send, args=(i, r)) for i, r in enumerate(requests)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(REQUEST_TIMEOUT_SECONDS)
    return responses


def count(stores, table, claim_id=CLAIM):
    """Count the rows of a table for a claim.

    Args:
        stores: one copy's stores (Stores).
        table: "pending_proposals", "review_decisions" or "payments" (str, trusted).
        claim_id: the claim (str).
    Returns:
        int: the number of rows.
    """
    with stores.database.connection() as connection:
        return connection.execute(f"SELECT count(*) FROM {table} WHERE claim_id = %s", (claim_id,)).fetchone()[0]


def event_types(stores):
    """The audit trail of the claim as a list of event types.

    Args:
        stores: one copy's stores (Stores).
    Returns:
        list[str]: in the order recorded.
    """
    return [str(event.event_type) for event in stores.audit_log.events_for(CLAIM)]


def race_two_runs(copies):
    """Both copies run the agent on CLAIM after both checked that no proposal waits.

    Args:
        copies: the two copies (Copies).
    Returns:
        tuple: (the two responses, MeetingPoint that says whether both really met).
    """
    meeting = copies.arm_both("submit")
    answers = race(lambda: copies.first.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER)),
                   lambda: copies.second.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER)))
    return answers, meeting


def race_two_decisions(copies, second_action):
    """Two people decide the waiting proposal after both read it: one approves, the other approves or rejects.

    Args:
        copies: the two copies (Copies).
        second_action: what the second person does, "approve" or "reject" (str).
    Returns:
        tuple: (the two responses, MeetingPoint that says whether both really met).
    """
    copies.first.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    meeting = copies.arm_both("pending_for")
    second_path = "approve" if second_action == "approve" else "reject"
    second_body = None if second_action == "approve" else {"reason": "Quote too high"}
    answers = race(lambda: copies.first.post(f"/proposals/{CLAIM}/approve", headers=as_account(JUNIOR_OWNER)),
                   lambda: copies.second.post(f"/proposals/{CLAIM}/{second_path}", json=second_body, headers=as_account(MANAGER)))
    return answers, meeting


def test_two_copies_running_the_agent_at_once_leave_one_proposal(copies):
    answers, meeting = race_two_runs(copies)
    assert meeting.met, "both runs must have checked the claim before either one wrote"
    assert count(copies.stores, "pending_proposals") == 1
    assert event_types(copies.stores).count(EventType.SUBMITTED_FOR_APPROVAL) == 1


@pytest.mark.xfail(strict=True, reason="Bug: the copy that loses the race fails with a 500 (the queue raises ValueError) instead of reporting the waiting proposal")
def test_two_copies_running_the_agent_at_once_both_get_a_clear_answer(copies):
    answers, meeting = race_two_runs(copies)
    assert meeting.met
    assert [a.status_code for a in answers if a.status_code >= 500] == []


@pytest.mark.parametrize("second_action", ["approve", "reject"])
def test_two_copies_deciding_at_once_make_one_decision_and_at_most_one_payment(copies, second_action):
    answers, meeting = race_two_decisions(copies, second_action)
    assert meeting.met, "both people must have read the proposal before either one decided"
    assert 200 in [a.status_code for a in answers]
    assert count(copies.stores, "review_decisions") == 1
    assert count(copies.stores, "pending_proposals") == 0
    assert event_types(copies.stores).count(EventType.HUMAN_DECISION) == 1
    approved = copies.stores.approval_queue.decision_for(CLAIM).outcome == "approved"
    assert count(copies.stores, "payments") == (1 if approved else 0)
    assert event_types(copies.stores).count(EventType.PAYMENT_ISSUED) == count(copies.stores, "payments")


@pytest.mark.xfail(strict=True, reason="Bug: the person who loses the race gets a 500 (the queue raises KeyError) instead of the 409 'no proposal is waiting'")
@pytest.mark.parametrize("second_action", ["approve", "reject"])
def test_the_person_who_loses_a_race_to_decide_is_told_the_proposal_is_gone(copies, second_action):
    answers, meeting = race_two_decisions(copies, second_action)
    assert meeting.met
    assert sorted(a.status_code for a in answers) == [200, 409]


def test_two_copies_paying_the_same_decision_at_once_pay_once(copies):
    copies.first.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    copies.first.post(f"/proposals/{CLAIM}/approve", headers=as_account(JUNIOR_OWNER))
    meeting = MeetingPoint(2)
    services = [copies.first.app.state.claims.payment_service, copies.second.app.state.claims.payment_service]
    results = [None, None]

    def pay(position):
        """Try to pay from one copy at the same moment as the other."""
        meeting.wait()
        results[position] = services[position].pay_approved(CLAIM)

    threads = [threading.Thread(target=pay, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(REQUEST_TIMEOUT_SECONDS)
    assert meeting.met
    assert count(copies.stores, "payments") == 1
    assert {str(r.status) for r in results} <= {"already_paid", "paid"}
    assert event_types(copies.stores).count(EventType.PAYMENT_ISSUED) == 1


@pytest.mark.xfail(strict=True, reason="Bug: two copies saving one conversation at the same moment overwrite each other, so lines are lost")
def test_two_copies_chatting_at_once_keep_every_line_of_the_conversation(copies):
    for copy, answer in ((copies.first, "Answer one."), (copies.second, "Answer two.")):
        copy.app.state.claims.model_factory = lambda answer=answer: ScriptedChatModel(replies=[AIMessage(content=answer)])
    answers = race(lambda: copies.first.post(f"/claims/{CLAIM}/messages", json={"text": "Question one"}, headers=as_account(JUNIOR_OWNER)),
                   lambda: copies.second.post(f"/claims/{CLAIM}/messages", json={"text": "Question two"}, headers=as_account(JUNIOR_OWNER)))
    assert [a.status_code for a in answers] == [200, 200], [a.text for a in answers]
    lines = [line["text"] for line in copies.first.get(f"/claims/{CLAIM}/conversation", headers=as_account(JUNIOR_OWNER)).json()]
    assert sorted(lines) == ["Answer one.", "Answer two.", "Question one", "Question two"]
