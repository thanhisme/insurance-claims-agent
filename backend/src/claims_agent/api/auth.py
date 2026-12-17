"""Who is calling: a verified Supabase access token, or in local development a header that names the account."""
from fastapi import Depends, Header, HTTPException, Request, status

from claims_agent.api.supabase_tokens import InvalidToken, SigningKeysUnavailable

ACCOUNT_HEADER = "X-Account-Id"
CUSTOMER_HEADER = "X-Customer-Id"
TOKEN_HEADER = "Authorization"
TOKEN_PREFIX = "Bearer "
NOT_A_CUSTOMER = "This sign-in is not linked to a customer"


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
    account = state.accounts.get(_verified_id(authorization, state.token_verifier.account_id))
    if account is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This sign-in is not linked to an active account")
    return account


def current_customer_id(authorization: str = Header(default="", alias=TOKEN_HEADER),
                        x_customer_id: str = Header(default="", alias=CUSTOMER_HEADER), state=Depends(get_state)):
    """Find the customer that is calling; a request can never name another customer once people sign in.

    Args:
        authorization: "Bearer <access token>", used when the app verifies tokens.
        x_customer_id: a customer id such as "C01", used only when the app has no token verifier.
        state: the shared state.
    Returns:
        str: the customer id; the caller must still check that the customer exists.
    Raises:
        HTTPException: 401 when the caller cannot be identified, 403 when the sign-in is not a customer's,
            503 when tokens cannot be checked right now.
    """
    if state.token_verifier is None:
        if not x_customer_id:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown or missing customer")
        return x_customer_id
    customer_id = _verified_id(authorization, state.token_verifier.customer_id)
    if not customer_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, NOT_A_CUSTOMER)
    return customer_id


def _verified_id(authorization, read_id):
    """Read an id from the access token in the Authorization header.

    Args:
        authorization: the header value (str).
        read_id: verifies a token and returns the id in it (SupabaseTokenVerifier.account_id or .customer_id).
    Returns:
        str: the id, "" when the token names none.
    Raises:
        HTTPException: 401 for a missing or untrusted token, 503 when the signing keys cannot be downloaded.
    """
    if not authorization.startswith(TOKEN_PREFIX):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in first")
    try:
        return read_id(authorization.removeprefix(TOKEN_PREFIX))
    except InvalidToken:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your sign-in is not valid or has expired") from None
    except SigningKeysUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Sign-in cannot be checked right now") from None
