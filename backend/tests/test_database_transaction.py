"""Database.transaction(): store calls in one block are kept together or dropped together. Needs SUPABASE_DB_URL."""
import threading

import pytest

CREATE = "CREATE TABLE IF NOT EXISTS transaction_probe (note text)"


@pytest.fixture
def probe(database):
    """An empty probe table in the test schema.

    Returns:
        Database: the test database; read the table with `notes(database)`.
    """
    with database.connection() as connection:
        connection.execute(CREATE)
        connection.execute("TRUNCATE transaction_probe")
    return database


def write(database, note):
    """Write one row as a store does, on its own borrowed connection.

    Args:
        database: the test Database (Database).
        note: the text to store (str).
    """
    with database.connection() as connection:
        connection.execute("INSERT INTO transaction_probe VALUES (%s)", (note,))


def notes(database):
    """Read what the table holds.

    Args:
        database: the test Database (Database).
    Returns:
        list[str]: the notes in the order written.
    """
    with database.connection() as connection:
        return [row[0] for row in connection.execute("SELECT note FROM transaction_probe ORDER BY ctid").fetchall()]


def test_writes_in_one_block_are_kept_together(probe):
    with probe.transaction():
        write(probe, "first")
        write(probe, "second")
    assert notes(probe) == ["first", "second"]


def test_an_error_in_the_block_drops_every_write_of_the_block(probe):
    with pytest.raises(RuntimeError):
        with probe.transaction():
            write(probe, "first")
            write(probe, "second")
            raise RuntimeError("the connection was lost")
    assert notes(probe) == []


def test_nothing_is_visible_to_others_before_the_block_ends(probe):
    seen_inside = []
    with probe.transaction():
        write(probe, "first")
        reader = threading.Thread(target=lambda: seen_inside.append(notes(probe)))  # another thread, so another connection
        reader.start()
        reader.join()
    assert seen_inside == [[]] and notes(probe) == ["first"]


def test_a_block_inside_a_block_joins_it_and_a_failure_drops_both(probe):
    with pytest.raises(RuntimeError):
        with probe.transaction():
            write(probe, "outer")
            with probe.transaction():
                write(probe, "inner")
            raise RuntimeError("fails after the inner block ended")
    assert notes(probe) == []


def test_after_a_block_ends_a_write_commits_on_its_own_again(probe):
    with pytest.raises(RuntimeError):
        with probe.transaction():
            write(probe, "dropped")
            raise RuntimeError("x")
    write(probe, "kept")
    assert notes(probe) == ["kept"]


def test_a_block_in_one_thread_does_not_capture_the_writes_of_another(probe):
    inside, release = threading.Event(), threading.Event()

    def hold_a_block_open():
        """Keep a transaction open until released, then drop it."""
        try:
            with probe.transaction():
                inside.set()
                release.wait(10)
                raise RuntimeError("dropped")
        except RuntimeError:
            pass

    holder = threading.Thread(target=hold_a_block_open)
    holder.start()
    inside.wait(10)
    write(probe, "from the main thread")  # not part of the other thread's block
    release.set()
    holder.join()
    assert notes(probe) == ["from the main thread"]
