"""The database drops the connection in the middle of a write: what is left behind, and can the person carry on.

Every store call is its own transaction, so a lost connection can fall between two writes that belong together (the decision
and its audit event, the decision and the payment). Each test lets one store call fail, one after the other, and looks at what
is stored and at what happens when the person tries again. Needs SUPABASE_DB_URL (a throw-away database).
"""
import os
import time
from dataclasses import dataclass

import psycopg
import pytest
from psycopg_pool import PoolTimeout

from claims_agent.claims.audit_log import EventType
from claims_agent.storage import database as database_module
from claims_agent.storage.database import Database
from claims_agent.storage.settings import ENV_DATABASE_URL, StorageBackend, StorageSettings
from conftest import TABLES
from test_api import CLAIM, JUNIOR_OWNER, as_account
from test_two_instances_postgres import start_instance

MOST_CALLS = 40  # more than any one request makes; the sweep stops by itself when a request is no longer cut short
UNREACHABLE_PORT = 1
SECRET = "do-not-print-me"
PROPOSED_AMOUNT = 16_000_000  # what the scripted run proposes for CL-1002


class ConnectionBreaker:
    """Counts the connections the stores borrow and makes one of them fail.

    Args:
        database: the Database the stores use (it is changed in place, so every store sees the breaker).
    """

    def __init__(self, database):
        self._borrow = database.connection
        self.borrowed = 0
        self.fail_on = None
        database.connection = self.connection

    def start_counting(self, fail_on=None):
        """Count from zero, and fail the Nth connection when given.

        Args:
            fail_on: which connection fails, counted from 1 (int or None for none).
        """
        self.borrowed, self.fail_on = 0, fail_on

    def connection(self):
        """Borrow a connection, or raise the error a lost connection gives.

        Returns:
            a context manager that yields a psycopg Connection.
        Raises:
            psycopg.OperationalError: on the connection chosen by start_counting.
        """
        self.borrowed += 1
        if self.borrowed == self.fail_on:
            raise psycopg.OperationalError("the connection was lost")
        return self._borrow()


@dataclass
class Try:
    """What one cut-short request left behind.

    Attributes:
        failed_call: which store call of the request was lost, counted from 1 (int).
        status: the HTTP status the person got (int).
        stored: what the stores held right after (dict, see left_behind).
        retry_status: the status when the person did the same thing again (int).
        stored_after_retry: what the stores held after that (dict).
    """

    failed_call: int
    status: int
    stored: dict
    retry_status: int
    stored_after_retry: dict


@pytest.fixture
def app(clean_database):
    """One copy of the app on the test schema, with a breaker on its database.

    Returns:
        tuple: (TestClient that answers 500 instead of raising, the stores, the ConnectionBreaker, the test Database).
    """
    settings = StorageSettings(StorageBackend.POSTGRES, os.environ[ENV_DATABASE_URL], clean_database.schema)
    client, stores, _ = start_instance(settings)
    return client, stores, ConnectionBreaker(stores.database), clean_database


def left_behind(stores):
    """What the stores hold for CL-1002.

    Args:
        stores: the stores of the app (Stores).
    Returns:
        dict: whether a proposal waits, the stored decision (outcome and approved amount, or None), the payments (amounts),
        and the audit events by type.
    """
    decision = stores.approval_queue.decision_for(CLAIM)
    return {"waiting": stores.approval_queue.pending_for(CLAIM) is not None,
            "decision": decision and (str(decision.outcome), decision.approved_amount),
            "paid": [payment.amount for payment in stores.payment_ledger.all_payments()],
            "events": sorted(str(event.event_type) for event in stores.audit_log.events_for(CLAIM))}


def empty_tables(database):
    """Empty every table, so the next try starts from nothing.

    Args:
        database: the test Database (Database).
    """
    with database.connection() as connection:
        connection.execute(f"TRUNCATE {TABLES} RESTART IDENTITY")


def cut_each_call(app, prepare, act):
    """Do one request again and again, each time losing the connection at a later store call, and write down what is left.

    Args:
        app: the `app` fixture's tuple.
        prepare: puts the claim in the state the request needs, with a healthy database (callable taking the client).
        act: the request, which is also what the person repeats (callable taking the client, returning the response).
    Returns:
        list[Try]: one for each store call the request makes, in order.
    """
    client, stores, breaker, database = app
    tries = []
    for failed_call in range(1, MOST_CALLS):
        empty_tables(database)
        prepare(client)
        breaker.start_counting(fail_on=failed_call)
        response = act(client)
        reached = breaker.borrowed >= failed_call
        breaker.start_counting()
        if not reached:
            return tries
        stored = left_behind(stores)
        retry = act(client)
        tries.append(Try(failed_call, response.status_code, stored, retry.status_code, left_behind(stores)))
    raise AssertionError("the request never ended")


def nothing(client):
    """Prepare nothing."""


def run_agent(client):
    """Let the agent handle the claim as its owner."""
    return client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))


def approve(client):
    """Approve the waiting proposal as the owner."""
    return client.post(f"/proposals/{CLAIM}/approve", headers=as_account(JUNIOR_OWNER))


def reject(client):
    """Reject the waiting proposal as the owner."""
    return client.post(f"/proposals/{CLAIM}/reject", json={"reason": "Not covered."}, headers=as_account(JUNIOR_OWNER))


def test_a_lost_connection_during_an_approval_never_pays_twice_or_pays_something_not_approved(app):
    tries = cut_each_call(app, run_agent, approve)
    assert len(tries) > 5
    for each in tries:
        for stored in (each.stored, each.stored_after_retry):
            assert len(stored["paid"]) <= 1, each
            assert not stored["paid"] or stored["decision"] == ("approved", stored["paid"][0]), each


def test_a_lost_connection_during_a_rejection_or_a_run_never_pays(app):
    for prepare, act in ((run_agent, reject), (nothing, run_agent)):
        tries = cut_each_call(app, prepare, act)
        assert tries and all(each.stored["paid"] == [] == each.stored_after_retry["paid"] for each in tries)


def test_a_lost_connection_during_a_run_never_leaves_two_proposals_and_the_person_can_run_again(app):
    for each in cut_each_call(app, nothing, run_agent):
        assert each.retry_status in (200, 409), each
        assert each.stored_after_retry["waiting"], each


@pytest.mark.xfail(strict=True, reason="BUG: if the connection is lost after the decision is stored and before the payment, the claim "
                                       "stays approved and unpaid, and pressing approve again only answers 409")
def test_an_approval_cut_short_can_be_finished_by_pressing_approve_again(app):
    unfinished = [each.failed_call for each in cut_each_call(app, run_agent, approve)
                  if each.stored_after_retry["paid"] != [PROPOSED_AMOUNT]]
    assert unfinished == []


@pytest.mark.xfail(strict=True, reason="BUG: every store call is its own transaction, so a decision, a proposal or a payment can be "
                                       "stored without its audit event when the connection is lost between the two writes")
@pytest.mark.parametrize("prepare,act", [(run_agent, approve), (run_agent, reject), (nothing, run_agent)])
def test_nothing_is_stored_without_its_audit_event(app, prepare, act):
    def lacks_an_event(each):
        """True when a proposal, a decision or a payment is stored and its audit event is not."""
        stored, events = each.stored, each.stored["events"]
        return ((stored["waiting"] and EventType.SUBMITTED_FOR_APPROVAL not in events)
                or (stored["decision"] and EventType.HUMAN_DECISION not in events)
                or (stored["paid"] and EventType.PAYMENT_ISSUED not in events))
    assert [each.failed_call for each in cut_each_call(app, prepare, act) if lacks_an_event(each)] == []


@pytest.mark.xfail(strict=True, reason="BUG: a failure that is not an HTTPException answers a bare text/plain 500, with no message "
                                       "for the page to show")
def test_a_database_failure_on_a_plain_route_answers_with_a_message_the_page_can_show(app):
    client, _, breaker, _ = app
    breaker.start_counting(fail_on=1)
    answer = client.get("/claims", headers=as_account(JUNIOR_OWNER))
    assert answer.status_code >= 500 and answer.headers["content-type"].startswith("application/json") and answer.json()["message"]


def test_connections_the_server_closed_while_the_app_slept_are_replaced_on_the_next_request(app):
    client, stores, _, _ = app
    assert run_agent(client).status_code == 200
    with psycopg.connect(os.environ[ENV_DATABASE_URL], autocommit=True) as admin:
        admin.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                      "WHERE datname = current_database() AND pid <> pg_backend_pid()")
    assert client.get("/claims", headers=as_account(JUNIOR_OWNER)).status_code == 200
    assert approve(client).status_code == 200 and left_behind(stores)["paid"] == [PROPOSED_AMOUNT]


def test_a_database_that_cannot_be_reached_stops_the_start_quickly_with_an_error_that_hides_the_password(monkeypatch):
    monkeypatch.setattr(database_module, "POOL_OPEN_TIMEOUT_SECONDS", 1)
    started = time.monotonic()
    with pytest.raises(PoolTimeout) as error:
        Database(f"postgresql://postgres:{SECRET}@127.0.0.1:{UNREACHABLE_PORT}/postgres", "claims")
    assert time.monotonic() - started < 10 and SECRET not in str(error.value)
