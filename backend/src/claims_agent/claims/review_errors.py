"""Why a review action was refused."""
from enum import StrEnum


class ReviewErrorCode(StrEnum):
    """Machine-readable reason, so an interface can show the right message."""

    NO_PENDING_PROPOSAL = "no_pending_proposal"  # nothing waits on the claim, or it was already decided
    NOT_PERMITTED = "not_permitted"  # the claim is assigned to someone else
    ROLE_TOO_LOW = "role_too_low"  # the proposal needs a higher role
    OVER_LIMIT = "over_limit"  # the amount is above the person's approval limit
    INVALID_AMOUNT = "invalid_amount"  # negative, or a changed amount on a rejection proposal
    REASON_REQUIRED = "reason_required"  # a rejection needs a reason
    NOT_UNDER_FRAUD_CHECK = "not_under_fraud_check"  # not flagged, already closed, or a proposal waits
    NOTHING_TO_PAY = "nothing_to_pay"  # no approved amount is waiting for its payment


class ReviewError(Exception):
    """A review action was refused; nothing was changed.

    Args:
        code: why it was refused (ReviewErrorCode).
        message: a sentence for the person (str).
    """

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message
