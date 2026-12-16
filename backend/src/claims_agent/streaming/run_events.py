"""The events an interface receives while the agent runs."""
from dataclasses import dataclass
from enum import StrEnum


class RunEventType(StrEnum):
    """What happened in the run."""

    THINKING = "thinking"  # a short line naming the step under way
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    GATE = "gate"  # the policy gate stopped a call
    TOKEN = "token"  # one paragraph of the final answer
    AWAITING_APPROVAL = "awaiting_approval"  # a proposal waits for a person
    DONE = "done"  # the whole result, always the last event of a run that finished
    ERROR = "error"  # the run failed, always the last event


@dataclass(frozen=True)
class RunEvent:
    """One event of a run.

    Args:
        type: what happened (RunEventType).
        data: its details, JSON-serialisable (dict).
    """

    type: RunEventType
    data: dict
