"""Who is calling. A header names the account for now; Supabase Auth replaces this later."""
from fastapi import Depends, Header, HTTPException, Request, status

ACCOUNT_HEADER = "X-Account-Id"


def get_state(request: Request):
    """Return the shared state of the running app.

    Args:
        request: the incoming request.
    Returns:
        AppState: the state set when the app was created.
    """
    return request.app.state.claims


def current_account(x_account_id: str = Header(default="", alias=ACCOUNT_HEADER), state=Depends(get_state)):
    """Find the account that is calling; the role always comes from the account, never from the request.

    Args:
        x_account_id: the account id sent in the X-Account-Id header, for example "A01".
        state: the shared state.
    Returns:
        Account: the caller.
    Raises:
        HTTPException: 401 when the header is missing or names no active account.
    """
    account = state.accounts.get(x_account_id)
    if account is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown or missing account")
    return account
