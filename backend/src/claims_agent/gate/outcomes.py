"""What the gate can answer, and which rule gave the answer."""
from enum import StrEnum


class Outcome(StrEnum):
    """The gate's verdict on one tool call."""

    ALLOW = "ALLOW"
    DENY = "DENY"
    REQUIRE_APPROVAL = "REQUIRE_APPROVAL"
    ALLOW_REDACTED = "ALLOW_REDACTED"


class Rule(StrEnum):
    """The rule that produced a verdict (docs/rules-catalog.md, section 7)."""

    G01 = "G01"
    G02 = "G02"
    G03 = "G03"
    G04 = "G04"
    G05 = "G05"
    G06 = "G06"
    G07 = "G07"
    NONE = "-"  # no rule had anything to say, the call is simply allowed
    UNKNOWN_CLAIM = "UNKNOWN_CLAIM"  # the claim id does not exist


BLOCKING_OUTCOMES = frozenset({Outcome.DENY, Outcome.REQUIRE_APPROVAL})  # the tool body must not run
