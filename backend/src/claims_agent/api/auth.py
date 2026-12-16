"""Who is calling: a verified Supabase access token, or in local development a header that names the account."""
from fastapi import Depends, Header, HTTPException, Request, status

from claims_agent.api.supabase_tokens import InvalidToken, SigningKeysUnavailable

ACCOUNT_HEADER = "X-Account-Id"
TOKEN_HEADER = "Authorization"
TOKEN_PREFIX = "Bearer "


def get_state(request: Request):
    """Return the shared state of the running app.

    Args:
        request: the incoming request.
    Returns:
        AppState: the state set when the app was created.
    """
    return request.app.state.claims


def current_account(authorization: str = Header(default="", alias=TOKEN_HEADER),
                    x_account_id: str = Header(default="", alias=ACCOUNT_HEADER), state=Depends(get_state)):
    """Find the account that is calling; the role always comes from the account, never from the request.

    Args:
        authorization: "Bearer <access token>", used when the app verifies tokens.
        x_account_id: an account id such as "A01", used only when the app has no token verifier.
        state: the shared state.
    Returns:
        Account: the caller.
    Raises:
        HTTPException: 401 when the caller cannot be identified, 403 when a signed-in person has no active account,
            503 when tokens cannot be checked right now.
    """
    if state.token_verifier is None:
        account = state.accounts.get(x_account_id)
        if account is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown or missing account")
        return account
    account = state.accounts.get(_verified_account_id(authorization, state.token_verifier))
    if account is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This sign-in is not linked to an active account")
    return account


def _verified_account_id(authorization, verifier):
    """Read the account id from the Authorization header.

    Args:
        authorization: the header value (str).
        verifier: checks the token (SupabaseTokenVerifier).
    Returns:
        str: the account id, "" when the token names none.
    Raises:
        HTTPException: 401 for a missing or untrusted token, 503 when the signing keys cannot be downloaded.
    """
    if not authorization.startswith(TOKEN_PREFIX):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in first")
    try:
        return verifier.account_id(authorization.removeprefix(TOKEN_PREFIX))
    except InvalidToken:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your sign-in is not valid or has expired") from None
    except SigningKeysUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Sign-in cannot be checked right now") from None
