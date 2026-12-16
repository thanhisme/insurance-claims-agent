"""What one run used and how often the gate stopped it, kept so the dashboard can add it up."""
from dataclasses import dataclass
from enum import StrEnum
from typing import Optional, Protocol


class RunKind(StrEnum):
    """What made the record."""

    CLAIM_RUN = "claim_run"  # the agent handling a claim
    CHAT = "chat"  # a message in a claim's conversation
    ASSISTANT = "assistant"  # a question to the Q&A assistant
    PAYMENT = "payment"  # a payment the gate stopped; no model is involved


@dataclass(frozen=True)
class RunUsage:
    """One line of the usage record.

    Args:
        occurred_at: ISO 8601 time the run ended (str).
        kind: what ran (RunKind).
        claim_id: the claim it was about, None for a question to the assistant (str or None).
        actor: account id of who started it, "SYSTEM" for a payment (str).
        model_calls: calls to the model (int >= 0).
        input_tokens: tokens sent to the model (int >= 0).
        output_tokens: tokens the model produced (int >= 0).
        cost_usd: list-price cost in dollars, None when the model has no known price (float or None).
        blocked_calls: actions the gate stopped (int >= 0).
    """

    occurred_at: str
    kind: RunKind
    claim_id: Optional[str]
    actor: str
    model_calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: Optional[float]
    blocked_calls: int


class UsageLog(Protocol):
    """Where usage records are kept (the run_usage table in Postgres)."""

    def record(self, usage):
        """Append one record; records are never edited or deleted.

        Args:
            usage: the record (RunUsage).
        """

    def all_usage(self):
        """Return every record.

        Returns:
            list[RunUsage]: in the order they were recorded.
        """
