"""Routes about accounts: who can be picked in development, and who is signed in."""
from fastapi import APIRouter, Depends, HTTPException, status

from claims_agent.api.auth import current_account, get_state
from claims_agent.api.schemas import AccountOut

router = APIRouter()


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(state=Depends(get_state)):
    """List the accounts for the development picker; hidden once people sign in, so staff names are not public."""
    if state.token_verifier is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sign in instead")
    return [_account_out(account) for account in state.accounts.values()]


@router.get("/me", response_model=AccountOut)
def signed_in_account(account=Depends(current_account)):
    """Tell the caller which account and role they are signed in as."""
    return _account_out(account)


def _account_out(account):
    """Shape an account for the answer.

    Args:
        account: the account (Account).
    Returns:
        AccountOut: id, name and role.
    """
    return AccountOut(user_id=account.user_id, full_name=account.full_name, role=str(account.role))
