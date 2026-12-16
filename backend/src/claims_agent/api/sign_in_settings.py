"""How a caller proves who they are, read from environment variables."""
import os
from dataclasses import dataclass
from enum import StrEnum

ENV_SIGN_IN = "CLAIMS_SIGN_IN"  # names of the environment variables read below
ENV_SUPABASE_URL = "SUPABASE_URL"


class SignInMode(StrEnum):
    """How the API learns who is calling."""

    HEADER = "header"  # the caller names an account and is believed; local development only
    SUPABASE = "supabase"  # the caller sends a Supabase access token that is verified


@dataclass(frozen=True)
class SignInSettings:
    """The chosen way of signing in.

    Args:
        mode: how callers are identified (SignInMode, or its string value).
        supabase_url: the Supabase project address such as "https://abc.supabase.co", required for SUPABASE (str).
    Raises:
        ValueError: if the mode is unknown, or SUPABASE has no https address.
    """

    mode: str = SignInMode.SUPABASE
    supabase_url: str = ""

    def __post_init__(self):
        """Reject settings that would leave sign-in broken at the first request."""
        object.__setattr__(self, "mode", SignInMode(self.mode))
        if self.mode == SignInMode.SUPABASE and not self.supabase_url.startswith("https://"):
            raise ValueError(f"{ENV_SUPABASE_URL} must be an https address; for local development without sign-in "
                             f"set {ENV_SIGN_IN}={SignInMode.HEADER}")


def load_sign_in_settings(environ=None):
    """Read the sign-in settings from environment variables.

    Args:
        environ: a mapping to read from (dict[str, str]); defaults to os.environ. Replaced in tests.
    Returns:
        SignInSettings: SUPABASE unless CLAIMS_SIGN_IN says otherwise, so a forgotten variable never leaves the API open.
    Raises:
        ValueError: if a value is invalid (see SignInSettings).
    """
    environ = os.environ if environ is None else environ
    return SignInSettings(mode=environ.get(ENV_SIGN_IN, SignInMode.SUPABASE), supabase_url=environ.get(ENV_SUPABASE_URL, ""))
