"""The outcomes of handling a claim."""
from enum import StrEnum


class Decision(StrEnum):
    """What the agent proposes for a claim (docs/rules-catalog.md, section 5)."""

    APPROVE_AUTO = "APPROVE_AUTO"
    NEEDS_ADJUSTER = "NEEDS_ADJUSTER"
    NEEDS_MANAGER = "NEEDS_MANAGER"
    DENY = "DENY"
    REQUEST_INFO = "REQUEST_INFO"
    FRAUD_REVIEW = "FRAUD_REVIEW"


class ApproverRole(StrEnum):
    """Who must approve a proposal; NONE when no approval step is needed."""

    NONE = "none"
    JUNIOR = "junior"
    SENIOR = "senior"
    MANAGER = "manager"
