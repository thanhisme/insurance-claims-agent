"""The fraud signals a claim can show (docs/rules-catalog.md, section 6) and what they mean for routing. F1 to F3 are computed from records."""
from dataclasses import dataclass
from enum import StrEnum

NEW_POLICY_DAYS = 30  # F1: an incident fewer than this many days after the start date
MANY_PAID_CLAIMS = 3  # F2: this many paid claims, or more, by the customer in the window
PAID_CLAIMS_WINDOW_DAYS = 365
QUOTE_MULTIPLIER = 3  # F3: a quote above this many times the median of the incident type
MEDIAN_QUOTE_BY_INCIDENT = {"collision": 15_000_000, "flood": 25_000_000, "fire": 40_000_000, "theft": 15_000_000}  # VND
FRAUD_REVIEW_SIGNALS = 2  # this many signals, or more, send the claim to fraud review


class FraudSignal(StrEnum):
    """Fraud signal codes. Two or more signals send a claim to fraud review."""

    F1_NEW_POLICY = "F1"  # incident less than 30 days after the policy start date
    F2_MANY_PAID_CLAIMS = "F2"  # 3 or more paid claims by the same customer in the previous 365 days
    F3_INFLATED_QUOTE = "F3"  # quote above 3 times the median for the incident type, except total loss
    F4_STORY_MISMATCH = "F4"  # the description contradicts the incident type; judged by the model, not computed


class FraudRouting(StrEnum):
    """What the number of signals means for the claim."""

    NONE = "NONE"  # no signal: handled by the payout alone
    RAISE_TO_ADJUSTER = "RAISE_TO_ADJUSTER"  # one signal: a person must look, the claim is never auto-approved
    FRAUD_REVIEW = "FRAUD_REVIEW"  # two or more: flag as suspected fraud, no payment


@dataclass(frozen=True)
class FraudFacts:
    """The facts F1 to F3 are computed from.

    Args:
        incident_type: collision, fire, flood or theft (str).
        incident_date: day of the incident (date).
        policy_start: first day of the policy (date).
        quote_amount: the repair quote in VND (int >= 0).
        total_loss: the claim is a total loss, which F3 does not apply to (bool).
        paid_claims_last_year: paid claims of the same customer (all their policies) that happened in the 365 days before this incident (int >= 0).
    """

    incident_type: str
    incident_date: object
    policy_start: object
    quote_amount: int
    total_loss: bool
    paid_claims_last_year: int


@dataclass(frozen=True)
class FraudAssessment:
    """The signals a claim shows.

    Args:
        signals: the signals found, in the order F1 to F4 (tuple[FraudSignal]).
    """

    signals: tuple

    @property
    def routing(self):
        """What the count of signals means (FraudRouting)."""
        if len(self.signals) >= FRAUD_REVIEW_SIGNALS:
            return FraudRouting.FRAUD_REVIEW
        return FraudRouting.RAISE_TO_ADJUSTER if self.signals else FraudRouting.NONE


def computed_signals(facts):
    """Find the signals that records alone show: F1, F2 and F3.

    Args:
        facts: the claim's facts (FraudFacts).
    Returns:
        tuple[FraudSignal]: the signals found, in order.
    """
    found = []
    if 0 <= (facts.incident_date - facts.policy_start).days < NEW_POLICY_DAYS:
        found.append(FraudSignal.F1_NEW_POLICY)
    if facts.paid_claims_last_year >= MANY_PAID_CLAIMS:
        found.append(FraudSignal.F2_MANY_PAID_CLAIMS)
    if not facts.total_loss and facts.quote_amount > MEDIAN_QUOTE_BY_INCIDENT[facts.incident_type] * QUOTE_MULTIPLIER:
        found.append(FraudSignal.F3_INFLATED_QUOTE)
    return tuple(found)


def assess_fraud(facts, story_mismatch=False):
    """Count the signals of a claim.

    Args:
        facts: the claim's facts (FraudFacts).
        story_mismatch: the model judged that the description contradicts the incident type, F4 (bool).
    Returns:
        FraudAssessment: F1 to F3 from the records, plus F4 when the model said so.
    """
    signals = computed_signals(facts)
    return FraudAssessment((*signals, FraudSignal.F4_STORY_MISMATCH) if story_mismatch else signals)
