"""Verifies a Supabase access token with the project's public signing keys, so no secret is needed."""
import jwt

AUTH_PATH = "/auth/v1"
KEYS_PATH = "/.well-known/jwks.json"
SIGNING_ALGORITHMS = ["ES256", "RS256"]  # public-key only, so a token cannot be forged with a shared secret
AUDIENCE = "authenticated"
ACCOUNT_CLAIM = "account_id"  # kept in app_metadata, which the signed-in person cannot edit
KEY_CACHE_SECONDS = 300  # Supabase asks for at most 10 minutes, so a revoked key stops working soon
FETCH_TIMEOUT_SECONDS = 10


class InvalidToken(Exception):
    """The token is malformed, expired, from another project, or not signed by this project."""


class SigningKeysUnavailable(Exception):
    """The public keys could not be downloaded, so no token can be judged."""


class SupabaseTokenVerifier:
    """Checks the access tokens of one Supabase project.

    Args:
        supabase_url: the project address such as "https://abc.supabase.co" (str).
    """

    def __init__(self, supabase_url):
        """Prepare the key download; nothing is fetched until the first token."""
        self.issuer = supabase_url.rstrip("/") + AUTH_PATH
        self.keys = jwt.PyJWKClient(self.issuer + KEYS_PATH, lifespan=KEY_CACHE_SECONDS, timeout=FETCH_TIMEOUT_SECONDS)

    def account_id(self, token):
        """Verify a token and read which account it belongs to.

        Args:
            token: the access token (str).
        Returns:
            str: the account id such as "A01", or "" when the signed-in person has none.
        Raises:
            InvalidToken: if the token cannot be trusted.
            SigningKeysUnavailable: if the public keys cannot be downloaded.
        """
        try:
            key = self.keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(token, key.key, algorithms=SIGNING_ALGORITHMS, audience=AUDIENCE, issuer=self.issuer,
                                options={"require": ["exp", "sub"]})
        except jwt.PyJWKClientConnectionError as error:
            raise SigningKeysUnavailable from error
        except jwt.PyJWTError as error:
            raise InvalidToken from error
        metadata = claims.get("app_metadata")
        account_id = metadata.get(ACCOUNT_CLAIM) if isinstance(metadata, dict) else None
        return account_id if isinstance(account_id, str) else ""
