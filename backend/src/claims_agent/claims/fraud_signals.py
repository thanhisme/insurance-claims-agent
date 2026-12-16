"""The fraud signals a claim can show (docs/rules-catalog.md, section 6)."""
from enum import StrEnum


class FraudSignal(StrEnum):
    """Fraud signal codes. Two or more signals send a claim to fraud review."""

    F1_NEW_POLICY = "F1"  # incident less than 30 days after the policy start date
    F2_MANY_PAID_CLAIMS = "F2"  # 3 or more paid claims by the same customer in the previous 365 days
    F3_INFLATED_QUOTE = "F3"  # quote above 3 times the median for the incident type, except total loss
    F4_STORY_MISMATCH = "F4"  # the description contradicts the incident type
