"""The keys that check sign-in tokens cannot be downloaded: people are refused with a clear answer, nothing is written, and it
passes by itself when the keys are back."""
import jwt
import pytest
from jwt.jwk_set_cache import JWKSetCache

from claims_agent.api.supabase_tokens import KEY_CACHE_SECONDS
from test_api import CLAIM
from test_api import client  # noqa: F401  the in-memory app
from test_sign_in import bearer, published_keys, signed, token  # noqa: F401  the app with sign-in turned on

OWNER = bearer(token("A01"))


class KeyServer:
    """Stands in for the place the signing keys are downloaded from, and can be switched off.

    Args:
        keys: the verifier's key client (jwt.PyJWKClient); its download is replaced.
    """

    def __init__(self, keys):
        self.keys = keys
        self.up = True
        self.downloads = 0
        keys.fetch_data = self.download

    def download(self):
        """Give the published keys, or fail as a network error does.

        Returns:
            dict: the key list.
        Raises:
            jwt.PyJWKClientConnectionError: when the server is switched off.
        """
        self.downloads += 1
        if not self.up:
            raise jwt.PyJWKClientConnectionError("no network")
        return published_keys()

    def forget_downloaded_keys(self):
        """Make the client download again on the next token, as it does when its copy is too old."""
        self.keys.jwk_set_cache = JWKSetCache(KEY_CACHE_SECONDS)


@pytest.fixture
def key_server(signed):  # noqa: F811
    """The signed-in app with its key download under the test's control.

    Returns:
        KeyServer: use `.up` to switch the download on and off.
    """
    return KeyServer(signed.app.state.claims.token_verifier.keys)


def test_a_key_the_app_already_holds_keeps_everyone_signed_in_through_an_outage(signed, key_server):  # noqa: F811
    assert signed.get("/me", headers=OWNER).status_code == 200
    key_server.up = False
    assert signed.get("/me", headers=OWNER).status_code == 200 and key_server.downloads == 1


def test_when_the_keys_are_missing_a_decision_is_refused_with_503_and_nothing_is_written(signed, key_server):  # noqa: F811
    assert signed.post(f"/claims/{CLAIM}/run-agent", headers=OWNER).status_code == 200
    key_server.forget_downloaded_keys()
    key_server.up = False
    state = signed.app.state.claims
    refused = signed.post(f"/proposals/{CLAIM}/approve", headers=OWNER)
    assert refused.status_code == 503 and refused.json()["detail"] == "Sign-in cannot be checked right now"
    assert state.approval_queue.pending_for(CLAIM) is not None and state.approval_queue.decision_for(CLAIM) is None
    assert state.payment_service.ledger.all_payments() == []


def test_when_the_keys_are_back_the_same_request_works_without_a_restart(signed, key_server):  # noqa: F811
    signed.post(f"/claims/{CLAIM}/run-agent", headers=OWNER)
    key_server.forget_downloaded_keys()
    key_server.up = False
    assert signed.post(f"/proposals/{CLAIM}/approve", headers=OWNER).status_code == 503
    key_server.up = True
    assert signed.post(f"/proposals/{CLAIM}/approve", headers=OWNER).status_code == 200
    assert len(signed.app.state.claims.payment_service.ledger.all_payments()) == 1


def test_the_agent_does_not_run_while_sign_in_cannot_be_checked(signed, key_server):  # noqa: F811
    key_server.forget_downloaded_keys()
    key_server.up = False
    assert signed.post(f"/claims/{CLAIM}/run-agent", headers=OWNER).status_code == 503
    assert signed.app.state.claims.approval_queue.pending_for(CLAIM) is None
