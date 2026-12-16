"""How long one agent run may go on: caps on model calls, tool calls, time and tokens."""
import os
from dataclasses import dataclass

ENV_MAX_MODEL_CALLS = "CLAIMS_RUN_MAX_MODEL_CALLS"  # names of the environment variables read below
ENV_MAX_TOOL_CALLS = "CLAIMS_RUN_MAX_TOOL_CALLS"
ENV_MAX_SECONDS = "CLAIMS_RUN_MAX_SECONDS"
ENV_MAX_TOTAL_TOKENS = "CLAIMS_RUN_MAX_TOTAL_TOKENS"

# Measured on the 3-tool agent: about 3 tool calls and 5,900 tokens in 5 seconds; the defaults leave room to grow.
DEFAULT_MAX_MODEL_CALLS = 8
DEFAULT_MAX_TOOL_CALLS = 10
DEFAULT_MAX_SECONDS = 90.0
DEFAULT_MAX_TOTAL_TOKENS = 40_000

GRAPH_STEPS_PER_MODEL_CALL = 3  # before-model hook of the run caps, model, tools
RAILS_STEPS_PER_MODEL_CALL = 2  # the guardrail middleware adds a before-model and an after-model step
GRAPH_STEPS_SPARE = 10  # start and end nodes plus slack


@dataclass(frozen=True)
class RunLimits:
    """The caps of one run. A run that reaches one stops and says which.

    Args:
        max_model_calls: model calls in one run (int >= 1).
        max_tool_calls: tool calls in one run; a call past the cap is refused before its body runs (int >= 1).
        max_seconds: wall-clock seconds, checked before each model call, so a run can overshoot by one model call (float > 0).
        max_total_tokens: input plus output tokens added up over the run, a stand-in for cost (int >= 1).
    Raises:
        ValueError: if a field is outside its limits.
    """

    max_model_calls: int = DEFAULT_MAX_MODEL_CALLS
    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS
    max_seconds: float = DEFAULT_MAX_SECONDS
    max_total_tokens: int = DEFAULT_MAX_TOTAL_TOKENS

    def __post_init__(self):
        """Reject a cap that would stop every run before it starts."""
        if self.max_model_calls < 1:
            raise ValueError("max_model_calls must be >= 1")
        if self.max_tool_calls < 1:
            raise ValueError("max_tool_calls must be >= 1")
        if self.max_seconds <= 0:
            raise ValueError("max_seconds must be > 0")
        if self.max_total_tokens < 1:
            raise ValueError("max_total_tokens must be >= 1")

    def graph_step_backstop(self, extra_steps_per_model_call=0):
        """LangGraph's own step cap for these limits, set above ours so our stop always comes first.

        Every middleware hook is a graph step on each loop, so a graph with more middleware needs a higher cap or LangGraph
        raises GraphRecursionError before the model-call cap is reached.

        Args:
            extra_steps_per_model_call: steps that other middleware add to each model call (int >= 0), for example RAILS_STEPS_PER_MODEL_CALL.
        Returns:
            int: the recursion limit to give the agent graph.
        """
        return (GRAPH_STEPS_PER_MODEL_CALL + extra_steps_per_model_call) * self.max_model_calls + GRAPH_STEPS_SPARE


def load_run_limits(environ=None):
    """Build RunLimits from the CLAIMS_RUN_* environment variables, falling back to the defaults.

    Args:
        environ: mapping to read from (dict[str, str] or None). None means os.environ.
    Returns:
        RunLimits: validated limits.
    Raises:
        ValueError: if a variable is not a number or a value is out of range.
    """
    env = os.environ if environ is None else environ
    return RunLimits(
        max_model_calls=int(env.get(ENV_MAX_MODEL_CALLS, DEFAULT_MAX_MODEL_CALLS)),
        max_tool_calls=int(env.get(ENV_MAX_TOOL_CALLS, DEFAULT_MAX_TOOL_CALLS)),
        max_seconds=float(env.get(ENV_MAX_SECONDS, DEFAULT_MAX_SECONDS)),
        max_total_tokens=int(env.get(ENV_MAX_TOTAL_TOKENS, DEFAULT_MAX_TOTAL_TOKENS)),
    )
