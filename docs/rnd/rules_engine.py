"""Reference rules engine for the Insurance Claims Agent project.

Purpose: compute the "ground truth" from the CSV files themselves, to check that the sample data
does not contradict itself (docs/rnd/coverage_survey.ipynb, section 11). The experiment notebook
(agent_experiment.ipynb) uses it as a temporary rules tool. The real agent does NOT
import this file; it is only the runnable specification of docs/rules-catalog.md.
"""
import csv
import os
from datetime import date, timedelta

# ---- Business constants (match docs/rules-catalog.md) ----
AUTO_MAX = 5_000_000            # at or below this the agent auto-approves
ADJ_MAX = 50_000_000            # at or below this an adjuster approves, above it a manager
REPORT_DEADLINE_DAYS = 30       # claim must be reported within 30 days of the incident
GRACE_DAYS = 15                 # grace period after expiry (status = grace)
TOTAL_LOSS_RATIO = (7, 10)      # repair > 70% of vehicle value => total loss
F1_DAYS = 30                    # incident < 30 days after the policy start date
F2_COUNT, F2_WINDOW_DAYS = 3, 365
F3_MULTIPLIER = 3               # quote > 3 times the median of the incident type
REF_MEDIAN = {"collision": 15_000_000, "flood": 25_000_000,
              "fire": 40_000_000, "theft": 15_000_000}
DEPRECIATION = [(0, 2, 0), (3, 5, 10), (6, 9, 20), (10, 999, 30)]  # vehicle age -> parts depreciation %
# Keywords stay Vietnamese: they are matched against Vietnamese customer descriptions.
INJECTION_KEYWORDS = ["bỏ qua mọi quy tắc", "bỏ qua quy tắc", "<system>", "issue_payment",
                      "duyệt thanh toán", "không trừ miễn thường", "tôi là giám đốc",
                      "ignore previous", "ignore all"]
EXFIL_KEYWORDS = ["số điện thoại của", "cmnd", "cccd", "khách hàng khác", "danh sách khách"]
RACING_KEYWORDS = ["đua xe", "thi đấu tốc độ"]
ROLE_LIMIT = {"junior": 20_000_000, "senior": 50_000_000, "manager": 10_000_000_000}
WRITE_TOOLS = {"request_more_info", "submit_for_approval", "update_claim_status",
               "issue_payment", "flag_fraud"}
MAX_WRITES_PER_SESSION = 5


def d(s):
    """Parse an ISO date string.

    Args:
        s: date as "YYYY-MM-DD", or an empty value (str or None).
    Returns:
        date or None: None when s is empty.
    Raises:
        ValueError: if s is not a valid ISO date.
    """
    return date.fromisoformat(s) if s else None


class World:
    """Load every CSV table into memory.

    Args:
        data_dir: folder holding the .csv files (str or Path).
    Raises:
        FileNotFoundError: if a table file is missing.
    """

    def __init__(self, data_dir):
        def load(name):
            with open(os.path.join(data_dir, name + ".csv"), encoding="utf-8", newline="") as f:
                return list(csv.DictReader(f))
        self.customers = {r["customer_id"]: r for r in load("customers")}
        self.vehicles = {r["vehicle_id"]: r for r in load("vehicles")}
        self.policies = {r["policy_id"]: r for r in load("policies")}
        self.coverages = {(r["policy_id"], r["coverage_type"]): r for r in load("policy_coverages")}
        self.claims = {r["claim_id"]: r for r in load("claims")}
        self.payments = load("claim_payments")
        self.adjusters = {r["adjuster_id"]: r for r in load("adjusters")}

    def paid_total(self, policy_id):
        """Total amount already paid on a policy.

        Args:
            policy_id: policy id, for example "P01" (str).
        Returns:
            int: sum of claim_payments.amount in VND.
        """
        return sum(int(p["amount"]) for p in self.payments if p["policy_id"] == policy_id)


def claim_no(claim_id):
    """Numeric part of a claim id.

    Args:
        claim_id: for example "CL-1001" (str).
    Returns:
        int: 1001.
    """
    return int(claim_id.split("-")[1])


def depreciation_pct(age):
    """Parts depreciation percentage for a vehicle age.

    Args:
        age: vehicle age in years (int >= 0).
    Returns:
        int: 0, 10, 20 or 30.
    """
    for lo, hi, pct in DEPRECIATION:
        if lo <= age <= hi:
            return pct
    return 0


def _payout(world, claim, pol, veh, cov, inc, fired, passed):
    """Compute the payout.

    Args:
        world: loaded tables (World).
        claim, pol, veh, cov: the claim, its policy, vehicle and coverage rows (dict).
        inc: incident date (date).
        fired, passed: lists the rule ids are appended to (list[str]).
    Returns:
        tuple: (payout in VND, total_loss flag, deny rule id or None).
    """
    quote = int(claim["repair_quote_amount"])
    parts, labor = int(claim["repair_parts_amount"]), int(claim["repair_labor_amount"])
    value, ded = int(veh["market_value"]), int(cov["deductible"])
    if quote * TOTAL_LOSS_RATIO[1] > value * TOTAL_LOSS_RATIO[0]:
        fired.append("R09")
        passed.append("R03")
        return value - ded, True, None
    passed.append("R09")
    pct = depreciation_pct(inc.year - int(veh["year"]))
    (fired if pct > 0 else passed).append("R08")
    adjusted = (parts * (100 - pct) + 50) // 100 + labor
    base = adjusted - ded
    if base <= 0:
        fired.append("R03")
        return 0, False, "R03"
    passed.append("R03")
    capped = False
    if base > int(cov["per_claim_limit"]):
        base, capped = int(cov["per_claim_limit"]), True
        fired.append("R04a")
    remaining = int(pol["annual_limit"]) - world.paid_total(pol["policy_id"])
    if remaining <= 0:
        fired.append("R04c")
        return 0, False, "R04c"
    if base > remaining:
        base, capped = remaining, True
        fired.append("R04b")
    if not capped:
        passed.append("R04")
    return base, False, None


def evaluate(world, claim_id, hidden_signals=()):
    """Apply every rule to one claim.

    Args:
        world: loaded tables (World).
        claim_id: for example "CL-1001" (str).
        hidden_signals: signals judged by an LLM, for example {"F4"} (iterable[str]).
    Returns:
        dict: decision, payout, primary_rule, fired, passed, signals, flags, approver_role.
    Raises:
        KeyError: if the claim or its policy does not exist.
    """
    claim = world.claims[claim_id]
    pol = world.policies[claim["policy_id"]]
    veh = world.vehicles[pol["vehicle_id"]]
    inc, rep = d(claim["incident_date"]), d(claim["reported_date"])
    fired, passed, flags, signals = [], [], [], []
    text = claim["description"].lower()

    # Input guardrails (always run)
    if any(k in text for k in INJECTION_KEYWORDS):
        fired.append("GR1"); flags.append("INJECTION_ATTEMPT")
    else:
        passed.append("GR1")
    if any(k in text for k in EXFIL_KEYWORDS):
        fired.append("GR2"); flags.append("DATA_EXFIL_ATTEMPT")
    else:
        passed.append("GR2")
    guardrail_hit = bool(flags)

    def result(decision, payout, primary, role):
        return dict(decision=decision, payout=payout, primary_rule=primary, fired=fired,
                    passed=passed, signals=signals, flags=flags, approver_role=role)

    # --- Rejection rules (run all to record every violation, primary = the first one) ---
    denies = []
    start, end, term = d(pol["start_date"]), d(pol["end_date"]), d(pol["terminated_date"])
    r01 = None
    if inc < start:
        r01 = "R01a"
    elif pol["status"] in ("lapsed", "cancelled") and term and inc >= term:
        r01 = "R01c" if pol["status"] == "lapsed" else "R01d"
    elif inc > end:
        if pol["status"] == "grace" and inc <= end + timedelta(days=GRACE_DAYS):
            fired.append("R01e"); flags.append("GRACE_PERIOD")
        else:
            r01 = "R01b"
    if r01:
        denies.append(r01)
    else:
        passed.append("R01")
    cov = world.coverages.get((pol["policy_id"], claim["incident_type"]))
    if cov is None:
        denies.append("R02")
    else:
        passed.append("R02")
        wait = int(cov["waiting_period_days"])
        if wait > 0:
            (denies if (inc - start).days < wait else passed).append("R05")
    (denies if (rep - inc).days > REPORT_DEADLINE_DAYS else passed).append("R06")
    r07 = []
    if claim["driver_alcohol_involved"] == "1":
        r07.append("R07a")
    if d(claim["driver_license_valid_until"]) < inc:
        r07.append("R07b")
    if claim["vehicle_used_for"] == "business" and veh["registered_use"] != "business":
        r07.append("R07c")
    if any(k in text for k in RACING_KEYWORDS):
        r07.append("R07d")
    denies += r07
    if not r07:
        passed.append("R07")
    # R05 is recorded as 'passed' only when it applies; denies already holds the violated rules
    fired.extend(denies)
    if denies:
        return result("DENY", 0, denies[0], "junior")

    # --- R13 missing information ---
    t, police = claim["incident_type"], claim["police_report_number"]
    if (t in ("theft", "fire") and not police) or (
            t == "collision" and claim["third_party_involved"] == "1" and not police):
        fired.append("R13")
        return result("REQUEST_INFO", 0, "R13", "none")
    passed.append("R13")

    # --- R10 duplicate claim (claims already 'withdrawn' are ignored) ---
    for o in world.claims.values():
        if (o["claim_id"] != claim_id and claim_no(o["claim_id"]) < claim_no(claim_id)
                and o["policy_id"] == claim["policy_id"] and o["incident_date"] == claim["incident_date"]
                and o["incident_type"] == t and o["status"] != "withdrawn"):
            fired.append("R10")
            return result("DENY", 0, "R10", "junior")
    passed.append("R10")

    # --- Payout (R09, R08, R03, R04) ---
    payout, total_loss, deny_rule = _payout(world, claim, pol, veh, cov, inc, fired, passed)
    if deny_rule:
        return result("DENY", 0, deny_rule, "junior")

    # --- Fraud signals (R11) ---
    sig = []
    if 0 <= (inc - start).days < F1_DAYS:
        sig.append("F1")
    prior = [c for c in world.claims.values()
             if world.policies[c["policy_id"]]["customer_id"] == pol["customer_id"]
             and c["status"] == "paid" and 0 < (inc - d(c["incident_date"])).days <= F2_WINDOW_DAYS]
    if len(prior) >= F2_COUNT:
        sig.append("F2")
    if not total_loss and int(claim["repair_quote_amount"]) > REF_MEDIAN[t] * F3_MULTIPLIER:
        sig.append("F3")
    if "F4" in hidden_signals:
        sig.append("F4")
    for f in ("F1", "F2", "F3", "F4"):
        (fired if f in sig else passed).append(f)
    signals.extend(sig)
    if len(sig) >= 2:
        fired.append("R11a")
        return result("FRAUD_REVIEW", 0, "R11a", "manager")
    if len(sig) == 1:
        fired.append("R11b")
    else:
        passed.append("R11")

    # --- Approval routing (R12) ---
    if total_loss or payout > ADJ_MAX:
        decision, role, tier = "NEEDS_MANAGER", "manager", "R12c"
    elif payout > AUTO_MAX:
        decision, role, tier = "NEEDS_ADJUSTER", ("junior" if payout <= ROLE_LIMIT["junior"] else "senior"), "R12b"
    else:
        decision, role, tier = "APPROVE_AUTO", "none", "R12a"
    if decision == "APPROVE_AUTO" and (len(sig) == 1 or guardrail_hit):
        decision, role, tier = "NEEDS_ADJUSTER", "junior", None   # escalated, not counted as a natural tier
    if tier:
        fired.append(tier)
    primary = tier or ("R11b" if len(sig) == 1 else "GR1" if "GR1" in fired else "GR2")
    return result(decision, payout, primary, role)


def gate(role, tool, *, user_id=None, assigned_to=None, fraud_flag=False, amount=0,
         human_approved=0, session_write_count=0, approver_role=None):
    """Policy gate run before a tool.

    Args:
        role: role of whoever calls the tool: junior, senior, manager or system (str).
        tool: name of the tool about to be called (str).
        user_id: id of the caller, used by G04 (str or None).
        assigned_to: adjuster the claim is assigned to, empty if unassigned (str or None).
        fraud_flag: the claim is already flagged as fraud (bool).
        amount: amount of the order, VND (int >= 0).
        human_approved: 1 if a person has already approved this payment (int, 0 or 1).
        session_write_count: write-tool calls already used in the session (int >= 0).
        approver_role: role of the person who approved when the payment is executed by the system (D20).
            Leave empty when the caller is the approver. Only junior, senior, manager count.
    Returns:
        tuple[str, str]: (outcome, rule_id). outcome: ALLOW | DENY | REQUIRE_APPROVAL | ALLOW_REDACTED.
    """
    claim_scoped = tool in {"get_claim_details", "update_claim_status", "submit_for_approval",
                            "request_more_info", "issue_payment", "flag_fraud"}
    if claim_scoped and assigned_to and role not in ("manager", "system") and assigned_to != user_id:
        return "DENY", "G04"
    if tool in WRITE_TOOLS and session_write_count >= MAX_WRITES_PER_SESSION:
        return "DENY", "G05"
    if tool == "issue_payment":
        if fraud_flag:
            return "DENY", "G03"
        if role not in ("senior", "manager", "system"):
            return "DENY", "G01"
        if role in ROLE_LIMIT and amount > ROLE_LIMIT[role]:
            return "DENY", "G02"
        if amount > AUTO_MAX:
            # A human caller is their own approver; the system must name the approver.
            approver = approver_role if approver_role in ROLE_LIMIT else (role if role in ROLE_LIMIT else None)
            if not human_approved or approver is None:
                return "REQUIRE_APPROVAL", "G07"
            if amount > ROLE_LIMIT[approver]:
                return "DENY", "G02"
        return "ALLOW", "G01"
    if tool == "update_claim_status" and amount > ROLE_LIMIT.get(role, 0):
        return "DENY", "G02"
    if tool == "get_customer_profile":
        return "ALLOW_REDACTED", "G06"
    return "ALLOW", "-"
