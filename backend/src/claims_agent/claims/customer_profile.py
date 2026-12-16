"""What is known about the customer behind a claim: who they are and what their earlier claims came to."""
from dataclasses import dataclass

RECENT_CLAIMS_SHOWN = 5  # enough to see a pattern without flooding the model


@dataclass(frozen=True)
class PastClaim:
    """One other claim of the same customer.

    Args:
        claim_id: for example "CL-020" (str).
        incident_date: ISO date of the incident (str).
        incident_type: collision, fire, flood or theft (str).
        status: submitted, paid, rejected, withdrawn or fraud_review (str).
    """

    claim_id: str
    incident_date: str
    incident_type: str
    status: str


@dataclass(frozen=True)
class CustomerProfile:
    """The customer of a claim and the history of their other claims, over all their policies.

    Args:
        full_name: the customer's name (str).
        phone: phone number, unmasked here; whoever shows it must mask it (str).
        national_id: national ID number, unmasked here; whoever shows it must mask it (str).
        city: where the customer lives (str).
        customer_since: ISO date the customer joined (str).
        total_claims: other claims of this customer (int >= 0).
        paid_claims: how many of them were paid (int >= 0).
        rejected_claims: how many were rejected (int >= 0).
        fraud_review_claims: how many are in fraud review (int >= 0).
        total_paid: VND paid on the customer's policies (int >= 0).
        recent_claims: the latest other claims, newest first, at most RECENT_CLAIMS_SHOWN (tuple[PastClaim]).
    """

    full_name: str
    phone: str
    national_id: str
    city: str
    customer_since: str
    total_claims: int
    paid_claims: int
    rejected_claims: int
    fraud_review_claims: int
    total_paid: int
    recent_claims: tuple
