"""One saved conversation per claim: which thread it lives in, how to read it back, and how to repair it."""
import threading
from dataclasses import dataclass
from enum import StrEnum

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from claims_agent.agent.message_text import message_text

THREAD_PREFIX = "claim:"
TOOLS_NODE = "tools"  # name of the node create_agent runs the tools in
INTERRUPTED_TOOL_TEXT = "Interrupted: this tool call did not finish and was not made again."


class Speaker(StrEnum):
    """Who wrote a line of the conversation."""

    USER = "user"
    AGENT = "agent"


@dataclass(frozen=True)
class ConversationEntry:
    """One line of a claim's conversation, for showing it again after a reload.

    Args:
        speaker: who wrote it (Speaker).
        text: what was written (str, not empty).
    """

    speaker: Speaker
    text: str


def thread_id_for_claim(claim_id):
    """Name the conversation thread of a claim, so two claims never share one.

    Args:
        claim_id: for example "CL-1002" (str).
    Returns:
        str: the thread id.
    """
    return f"{THREAD_PREFIX}{claim_id}"


def saved_messages(checkpointer, claim_id):
    """Read the raw messages saved for a claim.

    Args:
        checkpointer: a LangGraph checkpoint saver, or None when nothing is kept.
        claim_id: the claim (str).
    Returns:
        list[BaseMessage]: every message of the thread in order; empty when nothing was saved.
    """
    if checkpointer is None:
        return []
    saved = checkpointer.get_tuple({"configurable": {"thread_id": thread_id_for_claim(claim_id)}})
    return list(saved.checkpoint["channel_values"].get("messages", [])) if saved else []


def conversation_entries(checkpointer, claim_id):
    """The part of a claim's saved conversation a person reads: their messages and the agent's words.

    Args:
        checkpointer: a LangGraph checkpoint saver.
        claim_id: the claim (str).
    Returns:
        list[ConversationEntry]: user and agent lines in order; tool traffic and empty lines are left out.
    """
    entries = []
    for message in saved_messages(checkpointer, claim_id):
        text = message_text(message)
        if text and isinstance(message, HumanMessage):
            entries.append(ConversationEntry(Speaker.USER, text))
        elif text and isinstance(message, AIMessage):
            entries.append(ConversationEntry(Speaker.AGENT, text))
    return entries


def unanswered_tool_calls(messages):
    """Find tool calls that never got a result, which happens when a run is killed while a tool runs.

    Args:
        messages: the saved messages (list[BaseMessage]).
    Returns:
        list[dict]: the tool calls (each with "id" and "name") that have no ToolMessage.
    """
    answered = {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}
    return [call for m in messages if isinstance(m, AIMessage) for call in m.tool_calls if call["id"] not in answered]


def close_unanswered_tool_calls(agent, config):
    """Answer every tool call left open in a saved conversation, because a model refuses a history with open calls.

    The calls are marked as interrupted and are not made again, so nothing is paid or written twice.

    Args:
        agent: the compiled agent that owns the checkpointer.
        config: the run config holding the thread id (dict).
    Returns:
        int: how many calls were closed (0 when the conversation was fine).
    """
    open_calls = unanswered_tool_calls(agent.get_state(config).values.get("messages", []))
    if open_calls:
        closing = [ToolMessage(content=INTERRUPTED_TOOL_TEXT, tool_call_id=c["id"], name=c["name"], status="error") for c in open_calls]
        agent.update_state(config, {"messages": closing}, as_node=TOOLS_NODE)  # the answer a tools step would have written
    return len(open_calls)


class ClaimLock:
    """The lock of one claim: a thread lock for this process and, when a database is given, a database lock for every other copy.

    Args:
        claim_id: the claim (str).
        database: where the lock between copies is held (Database or None). None locks this process only.
    """

    def __init__(self, claim_id, database=None):
        self._key = f"{THREAD_PREFIX}{claim_id}"
        self._database = database
        self._thread_lock = threading.Lock()
        self._database_lock = None  # only touched while the thread lock is held

    def __enter__(self):
        """Wait for the other threads of this process, then for the other copies of the app."""
        self._thread_lock.acquire()
        try:
            if self._database is not None:
                self._database_lock = self._database.hold_lock(self._key)
                self._database_lock.__enter__()
        except BaseException:
            self._thread_lock.release()
            raise
        return self

    def __exit__(self, *error):
        """Let go of both locks."""
        try:
            if self._database_lock is not None:
                holder, self._database_lock = self._database_lock, None
                holder.__exit__(*error)
        finally:
            self._thread_lock.release()


class ClaimLocks:
    """One lock per claim, so two requests on the same claim run one after the other and never write one thread at once.

    Args:
        database: gives the lock a reach over every copy of the app that shares it (Database or None). Without it the lock
            holds in this process only, which is enough for one server process.
    """

    def __init__(self, database=None):
        self._database = database
        self._guard = threading.Lock()
        self._locks = {}

    def lock_for(self, claim_id):
        """Get the lock of a claim; use it as `with locks.lock_for(claim_id):`.

        Args:
            claim_id: the claim (str).
        Returns:
            ClaimLock: the same lock for the same claim id.
        """
        with self._guard:
            if claim_id not in self._locks:
                self._locks[claim_id] = ClaimLock(claim_id, self._database)
            return self._locks[claim_id]
