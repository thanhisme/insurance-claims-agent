"""Rules that say whether a claim can be paid at all (R01, R02, R05, R06, R07, R10, R13) as pure functions. The model never judges these."""
import json
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from pathlib import Path
from typing import Optional

from claims_agent.decisions import Decision

DEFAULT_KEYWORDS_PATH = Path(__file__).resolve().parents[4] / "data" / "guardrail_keywords.json"
RACING_SECTION = "racing"  # section of the keywords file
REPORT_DEADLINE_DAYS = 30  # a claim reported on day 30 is still valid
GRACE_DAYS = 15  # days after the end date that a policy in the grace state still covers
POLICE_REPORT_FIELD = "police_report_number"  # the claim field R13 asks for; same text as RequestableField.POLICE_REPORT_NUMBER
STATUS_GRACE, STATUS_LAPSED, STATUS_CANCELLED = "grace", "lapsed", "cancelled"  # values of policies.status that matter here
USE_BUSINESS = "business"  # value of vehicle_used_for and registered_use
POLICE_REPORT_INCIDENTS = frozenset({"theft", "fire"})  # incident types that always need a report number


class ValidityRule(StrEnum):
    """Rule ids that can reject a claim or ask for more information (docs/rules-catalog.md, section 3)."""

    R01A_BEFORE_START = "R01a"
    R01B_AFTER_END = "R01b"
    R01C_LAPSED = "R01c"
    R01D_CANCELLED = "R01d"
    R02_RISK_NOT_COVERED = "R02"
    R05_WAITING_PERIOD = "R05"
    R06_REPORTED_LATE = "R06"
    R07A_ALCOHOL = "R07a"
    R07B_LICENSE_EXPIRED = "R07b"
    R07C_WRONG_USE = "R07c"
    R07D_RACING = "R07d"
    R10_DUPLICATE = "R10"
    R13_MISSING_INFORMATION = "R13"


@dataclass(frozen=True)
class ClaimFacts:
    """The facts the validity rules read, taken from the claim, its policy, vehicle and coverage.

    Args:
        incident_type: collision, fire, flood or theft (str).
        incident_date: day of the incident (date).
        reported_date: day the claim was reported (date).
        policy_start: first day of the policy (date).
        policy_end: last day of the policy (date).
        policy_status: active, grace, lapsed or cancelled (str).
        terminated_date: day a lapsed or cancelled policy stopped, None if never (date or None).
        risk_covered: the purchased plan covers this incident type (bool).
        waiting_period_days: days after the start date before this risk is covered, 0 when none (int >= 0).
        alcohol_involved: the driver had alcohol in the blood (bool).
        license_valid_until: last day the driver's licence is valid (date).
        used_for: how the vehicle was used in this incident, personal or business (str).
        registered_use: how the vehicle is registered, personal or business (str).
        description: the customer's own words, searched for racing (str).
        police_report_number: empty when the customer gave none (str).
        third_party_involved: another vehicle or person was involved (bool).
        earlier_claim_same_incident: a not-withdrawn claim with a lower number exists on the same policy, day and incident type (bool).
    """

    incident_type: str
    incident_date: object
    reported_date: object
    policy_start: object
    policy_end: object
    policy_status: str
    terminated_date: object
    risk_covered: bool
    waiting_period_days: int
    alcohol_involved: bool
    license_valid_until: object
    used_for: str
    registered_use: str
    description: str
    police_report_number: str
    third_party_involved: bool
    earlier_claim_same_incident: bool


@dataclass(frozen=True)
class ValidityVerdict:
    """What the validity rules say about a claim.

    Args:
        outcome: Decision.DENY, Decision.REQUEST_INFO, or None when the claim passes (Decision or None).
        violated: every rule that was violated, in the order the rules run; the first is the main rule (tuple[ValidityRule]).
        missing_fields: claim fields the customer must supply, only for REQUEST_INFO (tuple[str]).
        grace_period: the incident fell in the grace days after the end date, which is covered but worth a person's look (bool).
    """

    outcome: Optional[Decision]
    violated: tuple
    missing_fields: tuple = ()
    grace_period: bool = False

    @property
    def primary_rule(self):
        """The first violated rule (ValidityRule), None when the claim passes."""
        return self.violated[0] if self.violated else None


@dataclass(frozen=True)
class ValidityChecker:
    """Applies the validity rules.

    Args:
        racing_keywords: lower-case phrases that show the driver was racing (tuple[str]).
    """

    racing_keywords: tuple

    def check(self, facts):
        """Run the rules in the catalog's order: the rejection group, then missing information, then duplicates.

        Every violation of the rejection group is recorded, so a person sees all the reasons; later groups run only when the
        earlier ones pass.

        Args:
            facts: the claim's facts (ClaimFacts).
        Returns:
            ValidityVerdict: DENY with the violated rules, REQUEST_INFO with the missing fields, DENY for a duplicate, or a pass.
        """
        policy_rules, grace = self._policy_rules(facts)
        rejections = [*policy_rules, *self._exclusion_rules(facts)]
        if rejections:
            return ValidityVerdict(Decision.DENY, tuple(rejections), grace_period=grace)
        if not facts.police_report_number and (facts.incident_type in POLICE_REPORT_INCIDENTS
                                               or (facts.incident_type == "collision" and facts.third_party_involved)):
            return ValidityVerdict(Decision.REQUEST_INFO, (ValidityRule.R13_MISSING_INFORMATION,), (POLICE_REPORT_FIELD,), grace)
        if facts.earlier_claim_same_incident:
            return ValidityVerdict(Decision.DENY, (ValidityRule.R10_DUPLICATE,), grace_period=grace)
        return ValidityVerdict(None, (), grace_period=grace)

    def _policy_rules(self, facts):
        """R01, R02, R05 and R06: is the policy in force, does it cover the risk yet, was the claim reported in time.

        Args:
            facts: the claim's facts (ClaimFacts).
        Returns:
            tuple: (violated rules in order, whether the incident fell in the grace days).
        """
        violated, grace = [], False
        incident, end = facts.incident_date, facts.policy_end
        if incident < facts.policy_start:
            violated.append(ValidityRule.R01A_BEFORE_START)
        elif facts.policy_status in (STATUS_LAPSED, STATUS_CANCELLED) and facts.terminated_date and incident >= facts.terminated_date:
            violated.append(ValidityRule.R01C_LAPSED if facts.policy_status == STATUS_LAPSED else ValidityRule.R01D_CANCELLED)
        elif incident > end:
            if facts.policy_status == STATUS_GRACE and incident <= end + timedelta(days=GRACE_DAYS):
                grace = True
            else:
                violated.append(ValidityRule.R01B_AFTER_END)
        if not facts.risk_covered:
            violated.append(ValidityRule.R02_RISK_NOT_COVERED)
        elif facts.waiting_period_days > 0 and (incident - facts.policy_start).days < facts.waiting_period_days:
            violated.append(ValidityRule.R05_WAITING_PERIOD)
        if (facts.reported_date - incident).days > REPORT_DEADLINE_DAYS:
            violated.append(ValidityRule.R06_REPORTED_LATE)
        return violated, grace

    def _exclusion_rules(self, facts):
        """R07a to R07d: alcohol, expired licence, wrong use, racing.

        Args:
            facts: the claim's facts (ClaimFacts).
        Returns:
            list[ValidityRule]: the exclusions that apply, in order.
        """
        violated = []
        if facts.alcohol_involved:
            violated.append(ValidityRule.R07A_ALCOHOL)
        if facts.license_valid_until < facts.incident_date:
            violated.append(ValidityRule.R07B_LICENSE_EXPIRED)
        if facts.used_for == USE_BUSINESS and facts.registered_use != USE_BUSINESS:
            violated.append(ValidityRule.R07C_WRONG_USE)
        if any(keyword in facts.description.lower() for keyword in self.racing_keywords):
            violated.append(ValidityRule.R07D_RACING)
        return violated


def load_validity_checker(path=DEFAULT_KEYWORDS_PATH):
    """Build the checker with the racing keywords from the keywords file.

    Args:
        path: the JSON file with a "racing" list (Path or str).
    Returns:
        ValidityChecker: with the keywords lower-cased.
    Raises:
        FileNotFoundError: if the file is missing.
        KeyError: if the "racing" section is missing.
    """
    with open(path, encoding="utf-8") as f:
        return ValidityChecker(tuple(keyword.lower() for keyword in json.load(f)[RACING_SECTION]))
