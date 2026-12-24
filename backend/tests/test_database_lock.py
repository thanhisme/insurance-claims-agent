"""The lock between copies of the app: held in Postgres, released when the block ends. Needs SUPABASE_DB_URL."""
import threading

import pytest

from claims_agent.agent.conversation import ClaimLocks
from claims_agent.storage.database import Database

WAIT_SECONDS = 5
LET_GO_AT_ONCE = threading.Event()
LET_GO_AT_ONCE.set()  # for a holder that has nothing to wait for
SHORT_WAIT_SECONDS = 0.5  # long enough for a blocked thread to show that it is blocked


def try_to_hold(database, key, held, release):
    """Hold a lock from another thread, saying when it is held and waiting to be told to let go.

    Args:
        database: the database to lock in (Database).
        key: what to lock (str).
        held: set once the lock is held (threading.Event).
        release: wait for this before letting go (threading.Event).
    """
    with database.hold_lock(key):
        held.set()
        release.wait(WAIT_SECONDS)


def test_a_second_holder_of_the_same_key_waits_until_the_first_lets_go(database):
    first_held, second_held, release = threading.Event(), threading.Event(), threading.Event()
    first = threading.Thread(target=try_to_hold, args=(database, "claim:T1", first_held, release))
    second = threading.Thread(target=try_to_hold, args=(database, "claim:T1", second_held, LET_GO_AT_ONCE))
    first.start()
    assert first_held.wait(WAIT_SECONDS)
    second.start()
    assert not second_held.wait(SHORT_WAIT_SECONDS)
    release.set()
    assert second_held.wait(WAIT_SECONDS)
    first.join(WAIT_SECONDS)
    second.join(WAIT_SECONDS)


def test_another_key_is_not_blocked(database):
    first_held, other_held, release = threading.Event(), threading.Event(), threading.Event()
    first = threading.Thread(target=try_to_hold, args=(database, "claim:T2", first_held, release))
    other = threading.Thread(target=try_to_hold, args=(database, "claim:T3", other_held, release))
    first.start()
    assert first_held.wait(WAIT_SECONDS)
    other.start()
    assert other_held.wait(WAIT_SECONDS)
    release.set()
    first.join(WAIT_SECONDS)
    other.join(WAIT_SECONDS)


def test_the_lock_is_let_go_when_the_block_fails(database):
    with pytest.raises(RuntimeError):
        with database.hold_lock("claim:T4"):
            raise RuntimeError("the run failed")
    held = threading.Event()
    thread = threading.Thread(target=try_to_hold, args=(database, "claim:T4", held, LET_GO_AT_ONCE))
    thread.start()
    assert held.wait(WAIT_SECONDS)
    thread.join(WAIT_SECONDS)


def test_a_claim_lock_with_a_database_takes_turns_and_is_let_go_after_an_error(database):
    locks = ClaimLocks(database)
    assert locks.lock_for("CL-T5") is locks.lock_for("CL-T5") and locks.lock_for("CL-T5") is not locks.lock_for("CL-T6")
    with pytest.raises(RuntimeError):
        with locks.lock_for("CL-T5"):
            raise RuntimeError("the run failed")
    with locks.lock_for("CL-T5"):  # would wait forever if the first block had kept the lock
        pass


def test_a_claim_lock_lets_go_of_the_thread_lock_when_the_database_cannot_be_reached():
    class UnreachableDatabase:
        """A database whose lock cannot be taken."""

        def hold_lock(self, key):
            """Fail as a database that is down would."""
            raise ConnectionError("database down")

    locks = ClaimLocks(UnreachableDatabase())
    for _ in range(2):  # the second try would hang if the first had kept the thread lock
        with pytest.raises(ConnectionError):
            with locks.lock_for("CL-T7"):
                pass
