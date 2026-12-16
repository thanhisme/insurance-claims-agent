"""The dashboard figures over the sample data and over what happens in the app."""
from claims_agent.api import routes_dashboard
from claims_agent.claims.audit_log import AuditEvent, EventType
from claims_agent.claims.review_decision import ReviewDecision, ReviewOutcome
from claims_agent.dashboard.claim_status import current_status, ClaimStatus
from claims_agent.roles import Role
from test_api import CLAIM, JUNIOR_OWNER, MANAGER, OTHER_JUNIOR, as_account, client  # noqa: F401  (client is a fixture)


def figures(client, account_id=MANAGER):
    """Read the dashboard as one account."""
    response = client.get("/dashboard", headers=as_account(account_id))
    assert response.status_code == 200
    return response.json()


def test_the_figures_of_the_untouched_sample_data(client):  # noqa: F811
    body = figures(client)
    assert body["status_counts"] == {"submitted": 93, "paid": 21, "rejected": 4, "fraud_review": 1, "withdrawn": 1,
                                     "waiting_approval": 0, "approved_unpaid": 0}
    assert (body["decided"], body["auto_approved"], body["approved_by_person"], body["rejected"]) == (25, 8, 13, 4)
    assert body["modified_share"] == 4 / 17
    assert body["average_days_to_decision"] > 0 and body["guardrail_flags"] == 0 and body["queue"] == []


def test_each_person_counts_only_the_claims_they_may_see(client):  # noqa: F811
    totals = [sum(figures(client, account)["status_counts"].values()) for account in (JUNIOR_OWNER, OTHER_JUNIOR, MANAGER)]
    assert totals[0] < totals[2] and totals[1] < totals[2] == 120


def test_a_claim_moves_from_submitted_to_waiting_to_paid(client, monkeypatch):  # noqa: F811
    client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(JUNIOR_OWNER))
    request = client.app.state.claims.approval_queue.pending_for(CLAIM)
    monkeypatch.setattr(routes_dashboard, "now_iso", lambda: request.submitted_at[:10] + "T23:59:59")
    waiting = figures(client, JUNIOR_OWNER)
    assert waiting["status_counts"]["waiting_approval"] == 1 and waiting["queue"][0]["claim_id"] == CLAIM
    assert waiting["queue"][0]["payout"] == 16_000_000 and waiting["queue"][0]["waiting_seconds"] >= 0
    assert figures(client, OTHER_JUNIOR)["queue"] == []
    client.post(f"/proposals/{CLAIM}/approve", json={"amount": 15_000_000}, headers=as_account(JUNIOR_OWNER))
    done = figures(client)
    assert done["status_counts"]["paid"] == 22 and done["status_counts"]["submitted"] == 92 and done["queue"] == []
    assert (done["decided"], done["approved_by_person"], done["modified_share"]) == (26, 14, 5 / 18)


def test_only_the_guardrail_flags_of_visible_claims_are_counted(client):  # noqa: F811
    log = client.app.state.claims.audit_log
    log.record(AuditEvent(CLAIM, EventType.GUARDRAIL_FLAGGED, "agent", "2026-12-16T10:00:00", "INJECTION_ATTEMPT"))
    assert figures(client)["guardrail_flags"] == 1 and figures(client, OTHER_JUNIOR)["guardrail_flags"] == 0


def test_the_dashboard_needs_an_account(client):  # noqa: F811
    assert client.get("/dashboard").status_code == 401


def test_refusing_a_proposed_denial_decides_nothing_and_approving_it_rejects(client):  # noqa: F811
    overview = next(c for c in client.app.state.claims.repository.claim_overviews() if c.claim_id == CLAIM)

    def status(outcome, proposed, approved):
        decision = ReviewDecision(CLAIM, outcome, "A01", Role.JUNIOR, approved, proposed, "", "2026-12-16T10:00:00")
        return current_status(overview, False, False, decision)

    assert status(ReviewOutcome.REJECTED, 0, 0) == ClaimStatus.SUBMITTED
    assert status(ReviewOutcome.APPROVED, 0, 0) == status(ReviewOutcome.REJECTED, 5, 0) == ClaimStatus.REJECTED
    assert status(ReviewOutcome.APPROVED, 5, 5) == ClaimStatus.APPROVED_UNPAID
