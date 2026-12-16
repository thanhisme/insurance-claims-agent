"""Sign-in with Supabase access tokens, using keys made here so nothing is downloaded."""
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from claims_agent.api.auth import ACCOUNT_HEADER
from claims_agent.api.sign_in_settings import SignInMode, load_sign_in_settings
from claims_agent.api.supabase_tokens import SupabaseTokenVerifier
from test_api import client  # noqa: F401  the in-memory app

PROJECT = "https://project.supabase.co"
KEY_ID = "test-key"
PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())


def published_keys():
    """The key list the project would publish for PRIVATE_KEY.

    Returns:
        dict: a JWKS with one public key.
    """
    jwk = jwt.algorithms.ECAlgorithm.to_jwk(PRIVATE_KEY.public_key(), as_dict=True)
    return {"keys": [{**jwk, "kid": KEY_ID, "alg": "ES256", "use": "sig"}]}


def token(account_id="A01", key=PRIVATE_KEY, algorithm="ES256", **changes):
    """An access token shaped like Supabase's.

    Args:
        account_id: put in app_metadata; None leaves it out (str).
        key: signing key.
        algorithm: signing algorithm (str).
        **changes: claims to replace, for example exp or aud.
    Returns:
        str: the signed token.
    """
    metadata = {"provider": "email"} if account_id is None else {"provider": "email", "account_id": account_id}
    claims = {"iss": f"{PROJECT}/auth/v1", "aud": "authenticated", "sub": "user-1", "exp": int(time.time()) + 600,
              "app_metadata": metadata, **changes}
    return jwt.encode(claims, key, algorithm=algorithm, headers={"kid": KEY_ID})


def bearer(value):
    """Header carrying an access token.

    Args:
        value: the token (str).
    Returns:
        dict[str, str]: the header.
    """
    return {"Authorization": f"Bearer {value}"}


@pytest.fixture
def signed(client, monkeypatch):  # noqa: F811
    """The app with sign-in turned on.

    Returns:
        TestClient: calls need a token.
    """
    verifier = SupabaseTokenVerifier(PROJECT)
    monkeypatch.setattr(verifier.keys, "fetch_data", published_keys)
    client.app.state.claims.token_verifier = verifier
    return client


def test_a_valid_token_signs_in_with_the_role_of_the_account(signed):
    me = signed.get("/me", headers=bearer(token("A01", user_metadata={"role": "manager"}, role="authenticated")))
    assert me.json()["user_id"] == "A01" and me.json()["role"] == "junior"
    assert signed.get("/claims", headers=bearer(token("A01"))).status_code == 200


def test_naming_an_account_is_no_longer_enough(signed):
    assert signed.get("/claims", headers={ACCOUNT_HEADER: "A03"}).status_code == 401
    assert signed.get("/claims", headers={"Authorization": "Bearer not-a-token"}).status_code == 401
    assert signed.get("/accounts").status_code == 404


@pytest.mark.parametrize("bad", [
    {"exp": 1},
    {"aud": "anon"},
    {"iss": "https://other.supabase.co/auth/v1"},
    {"key": ec.generate_private_key(ec.SECP256R1())},
    {"key": "a-shared-secret-of-at-least-32-bytes!!", "algorithm": "HS256"},
])
def test_an_untrusted_token_is_refused(signed, bad):
    assert signed.get("/me", headers=bearer(token(**bad))).status_code == 401


def test_a_person_without_an_account_is_refused_even_if_they_claim_one_themselves(signed):
    assert signed.get("/me", headers=bearer(token(None, user_metadata={"account_id": "A03"}))).status_code == 403
    assert signed.get("/me", headers=bearer(token("A99"))).status_code == 403


def test_unreachable_signing_keys_refuse_everyone(signed, monkeypatch):
    def fail():
        raise jwt.PyJWKClientConnectionError("no network")

    monkeypatch.setattr(signed.app.state.claims.token_verifier.keys, "fetch_data", fail)
    assert signed.get("/me", headers=bearer(token())).status_code == 503


def test_without_sign_in_the_header_still_works(client):  # noqa: F811
    assert client.get("/me", headers={ACCOUNT_HEADER: "A02"}).json()["role"] == "senior"


def test_sign_in_settings():
    assert load_sign_in_settings({"CLAIMS_SIGN_IN": "header"}).mode == SignInMode.HEADER
    assert load_sign_in_settings({"CLAIMS_SIGN_IN": "supabase", "SUPABASE_URL": PROJECT}).supabase_url == PROJECT
    for environ in ({}, {"CLAIMS_SIGN_IN": "supabase"}, {"CLAIMS_SIGN_IN": "supabase", "SUPABASE_URL": "http://x"},
                    {"CLAIMS_SIGN_IN": "none"}):
        with pytest.raises(ValueError):
            load_sign_in_settings(environ)
