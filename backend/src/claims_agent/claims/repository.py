"""How the agent's tools read claims; the database implements this in production, a CSV folder today."""
from typing import Protocol


class ClaimRepository(Protocol):
    """Read-only access to claims."""

    def get_claim(self, claim_id):
        """Return the claim's details that the agent may see.

        Args:
            claim_id: for example "CL-1002" (str).
        Returns:
            dict[str, str]: dates, incident type, description, repair amounts, garage, and so on; internal fields
            (status, fraud flag, assignment) are left out.
        Raises:
            KeyError: if the claim does not exist.
        """

    def list_submitted_claims(self):
        """List the claims that still wait for handling.

        Returns:
            list[dict[str, str]]: the agent-visible details of each submitted claim, in id order.
        """

    def get_payout_inputs(self, claim_id):
        """Return the facts the payout formula needs.

        Args:
            claim_id: for example "CL-1002" (str).
        Returns:
            PayoutInputs: amounts, vehicle age, deductible and limits for the claim.
        Raises:
            KeyError: if the claim, its policy or its coverage does not exist.
        """

    def get_claim_facts(self, claim_id):
        """Return the facts the validity rules read.

        Args:
            claim_id: for example "CL-1002" (str).
        Returns:
            ClaimFacts: dates, policy state, coverage, driver and vehicle facts, and whether an earlier claim covers the same incident.
        Raises:
            KeyError: if the claim or its policy does not exist.
        """

    def get_fraud_facts(self, claim_id):
        """Return the facts the fraud signals F1 to F3 are computed from.

        Args:
            claim_id: for example "CL-1061" (str).
        Returns:
            FraudFacts: dates, quote, whether it is a total loss, and the customer's paid claims in the previous 365 days.
        Raises:
            KeyError: if the claim or its policy does not exist.
        """

    def get_customer_profile(self, claim_id):
        """Return the customer behind a claim with the history of their other claims.

        Args:
            claim_id: for example "CL-1002" (str).
        Returns:
            CustomerProfile: with phone and national ID unmasked; the caller must mask them before showing.
        Raises:
            KeyError: if the claim, its policy or the customer does not exist.
        """


    def get_customer_claims(self, customer_id):
        """Return one customer's claims, for that customer's own status page.

        Args:
            customer_id: for example "C01" (str).
        Returns:
            CustomerClaims: the name and the claims of every policy of this customer.
        Raises:
            KeyError: if the customer does not exist.
        """

    def claim_overviews(self):
        """Return the bookkeeping facts of every claim, for the dashboard.

        Returns:
            list[ClaimOverview]: one per claim, in id order.
        """

    def past_decisions(self):
        """Return the decisions recorded in the sample tables.

        Returns:
            list[PastDecision]: in table order.
        """


class ClaimWriter(Protocol):
    """Write access to the claim fields the agent's write tools change."""

    def set_fraud_flag(self, claim_id):
        """Mark a claim as flagged for fraud; flagging again changes nothing.

        Args:
            claim_id: for example "CL-1061" (str).
        Raises:
            KeyError: if the claim does not exist.
        """
