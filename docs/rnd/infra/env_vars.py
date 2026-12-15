"""Reads environment variables for the infrastructure experiments and masks secret values when printing."""
import os
from urllib.parse import urlsplit

SECRET_NAMES = ("SUPABASE_DB_URL", "LANGFUSE_SECRET_KEY", "LANGFUSE_PUBLIC_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY")


def require_env(name):
    """Get the value of a required environment variable.

    Args:
        name: variable name, for example "SUPABASE_DB_URL" (str).
    Returns:
        str: the variable's value (non-empty).
    Raises:
        SystemExit: if the variable is missing or empty; the message names the variable only and never prints a value.
    """
    value = os.environ.get(name, "")
    if not value:
        raise SystemExit(f"Missing environment variable {name}. See the key setup instructions in the root README (set it with read -s, never paste it into chat).")
    return value


def secret_values():
    """Collect every secret value present in the environment so errors can be masked when printed.

    Returns:
        list[str]: strings to mask, including the password split out of the Supabase connection string.
    """
    values = [os.environ[n] for n in SECRET_NAMES if os.environ.get(n)]
    password = urlsplit(os.environ.get("SUPABASE_DB_URL", "")).password
    if password:
        values.append(password)
    return values


def scrub(text):
    """Replace every secret value in a string with "***".

    Args:
        text: the string to clean, for example an error message (str).
    Returns:
        str: the masked string.
    """
    for secret in sorted(secret_values(), key=len, reverse=True):
        text = text.replace(secret, "***")
    return text
