"""What one agent run did, step by step, with its totals."""
from dataclasses import dataclass
from enum import StrEnum
from typing import Optional


class StepKind(StrEnum):
    """What kind of step a trace holds."""

    MODEL = "model"
    TOOL = "tool"


@dataclass(frozen=True)
class TraceStep:
    """One model call or one tool call.

    Args:
        kind: model call or tool call (StepKind).
        name: the model name, or the tool name (str).
        seconds: how long it took (float >= 0).
        input_tokens: tokens sent to the model (int >= 0); 0 for a tool.
        output_tokens: tokens the model produced (int >= 0); 0 for a tool.
        blocked: a tool call the gate stopped before the tool ran (bool).
        error: the error text when the step failed (str or None).
        detail: for a tool, its arguments and the start of its result, for reading the trace (str).
    """

    kind: StepKind
    name: str
    seconds: float
    input_tokens: int = 0
    output_tokens: int = 0
    blocked: bool = False
    error: Optional[str] = None
    detail: str = ""


@dataclass(frozen=True)
class RunTrace:
    """The steps of one run and what they add up to.

    Args:
        steps: model and tool calls in the order they finished (tuple[TraceStep]).
        seconds: wall-clock time of the whole run (float >= 0).
        cost_usd: list-price cost of the model calls (float), None when the model has no known price.
    """

    steps: tuple
    seconds: float
    cost_usd: Optional[float] = None

    @property
    def model_calls(self):
        """How many times the model was called (int)."""
        return sum(1 for s in self.steps if s.kind == StepKind.MODEL)

    @property
    def tool_calls(self):
        """How many tool calls were made, including blocked ones (int)."""
        return sum(1 for s in self.steps if s.kind == StepKind.TOOL)

    @property
    def blocked_calls(self):
        """How many tool calls the gate stopped (int)."""
        return sum(1 for s in self.steps if s.blocked)

    @property
    def input_tokens(self):
        """Tokens sent to the model over the run (int)."""
        return sum(s.input_tokens for s in self.steps)

    @property
    def output_tokens(self):
        """Tokens the model produced over the run (int)."""
        return sum(s.output_tokens for s in self.steps)
