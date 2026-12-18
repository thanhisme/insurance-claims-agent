"""Creates the Supabase sign-ins of staff or customers and links each to its account or customer id.

An administrator runs it on their own machine: `uv run python -m claims_agent.create_sign_ins` for the staff,
with `--customers C01 C02` for those customers. `--email-name A06=demo` gives a person an email other than their id.
It needs SUPABASE_URL and SUPABASE_SECRET_KEY, and asks for each password so none is written anywhere.
"""
import argparse
import getpass
import os
import re
from dataclasses import dataclass
from pathlib import Path

import httpx

from claims_agent.accounts import load_accounts
from claims_agent.api.sign_in_settings import ENV_SUPABASE_URL
from claims_agent.api.supabase_tokens import ACCOUNT_CLAIM, AUTH_PATH, CUSTOMER_CLAIM
from claims_agent.claims.csv_repository import CsvClaimRepository

ENV_SECRET_KEY = "SUPABASE_SECRET_KEY"
SECRET_KEY_PREFIX = "sb_secret_"
USERS_PATH = "/admin/users"
DEFAULT_EMAIL_DOMAIN = "claims.example.com"
MIN_PASSWORD_LENGTH = 12  # the app will be on the internet
USERS_PER_PAGE = 200
EMAIL_NAME = re.compile(r"[a-z0-9._-]+")
DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "csv"


class SetupError(Exception):
    """A sign-in could not be created or updated."""


@dataclass(frozen=True)
class SignIn:
    """One sign-in to create.

    Args:
        person_id: account or customer id, for example "A01" or "C01" (str).
        description: who it is, shown when the password is asked (str).
        claim_name: ACCOUNT_CLAIM for staff, CUSTOMER_CLAIM for a customer (str).
    """

    person_id: str
    description: str
    claim_name: str


def staff_sign_ins(accounts):
    """Describe the sign-ins of staff accounts.

    Args:
        accounts: the accounts to link (iterable of Account).
    Returns:
        list[SignIn]: one per account.
    """
    return [SignIn(a.user_id, f"{a.full_name}, {a.role}", ACCOUNT_CLAIM) for a in accounts]


def customer_sign_ins(repository, customer_ids):
    """Describe the sign-ins of the named customers, checking every id before any password is asked.

    Args:
        repository: claim source (ClaimRepository).
        customer_ids: ids such as "C01", in any letter case (iterable of str).
    Returns:
        list[SignIn]: one per id.
    Raises:
        ValueError: if a customer does not exist.
    """
    people = []
    for customer_id in (value.upper() for value in customer_ids):
        try:
            name = repository.get_customer_claims(customer_id).full_name
        except KeyError:
            raise ValueError(f"No customer {customer_id} in the sample data") from None
        people.append(SignIn(customer_id, f"{name}, customer", CUSTOMER_CLAIM))
    return people


def admin_client(supabase_url, secret_key, transport=None):
    """Make an HTTP client for the Supabase admin API.

    Args:
        supabase_url: the project address, https (str).
        secret_key: an "sb_secret_..." key; it can do anything in the project, so it is never printed (str).
        transport: replaces the network in tests (httpx transport).
    Returns:
        httpx.Client: with the key in the `apikey` header only, as Supabase asks for these keys.
    Raises:
        ValueError: if the address is not https or the key is not a secret key.
    """
    if not supabase_url.startswith("https://"):
        raise ValueError(f"{ENV_SUPABASE_URL} must be the https address of the project")
    if not secret_key.startswith(SECRET_KEY_PREFIX):
        raise ValueError(f"{ENV_SECRET_KEY} must be a secret key starting with {SECRET_KEY_PREFIX}")
    return httpx.Client(base_url=supabase_url.rstrip("/") + AUTH_PATH, headers={"apikey": secret_key},
                        transport=transport, timeout=30)


def save_sign_in(client, email, password, person):
    """Create one sign-in, or give an existing one this password and link.

    Args:
        client: from admin_client (httpx.Client).
        email: the sign-in name (str).
        password: at least MIN_PASSWORD_LENGTH characters (str).
        person: who the sign-in belongs to (SignIn).
    Returns:
        str: "created" or "updated".
    Raises:
        SetupError: if Supabase refuses.
    """
    body = {"email": email, "password": password, "email_confirm": True, "app_metadata": {person.claim_name: person.person_id}}
    created = client.post(USERS_PATH, json=body)
    if created.is_success:
        return "created"
    user_id = _find_user_id(client, email) if created.status_code == httpx.codes.UNPROCESSABLE_ENTITY else None
    if user_id is None:
        raise SetupError(_refusal(created))
    updated = client.put(f"{USERS_PATH}/{user_id}", json=body)
    if not updated.is_success:
        raise SetupError(_refusal(updated))
    return "updated"


def _find_user_id(client, email):
    """Look for a user by email.

    Args:
        client: the admin client.
        email: the address to find (str).
    Returns:
        str | None: the user's id.
    Raises:
        SetupError: if the list cannot be read.
    """
    page = 1
    while True:
        response = client.get(USERS_PATH, params={"page": page, "per_page": USERS_PER_PAGE})
        if not response.is_success:
            raise SetupError(_refusal(response))
        users = response.json().get("users", [])
        if not users:
            return None
        for user in users:
            if user.get("email", "").lower() == email.lower():
                return user["id"]
        page += 1


def _refusal(response):
    """Describe a refused request without showing what was sent.

    Args:
        response: the answer (httpx.Response).
    Returns:
        str: the status and Supabase's message.
    """
    try:
        body = response.json()
        message = body.get("msg") or body.get("message") or body.get("error_code") or ""
    except ValueError:
        message = ""
    return f"Supabase answered {response.status_code} {message}".strip()


def parse_email_names(pairs):
    """Read the `ID=name` pairs given with --email-name.

    Args:
        pairs: texts such as "A06=demo" (iterable of str); the name is lower case letters, digits, dots, dashes or underscores.
    Returns:
        dict[str, str]: the name to use in the email, by upper-case person id.
    Raises:
        ValueError: if a pair is not written like that.
    """
    names = {}
    for pair in pairs:
        person_id, _, name = pair.partition("=")
        if not person_id.strip() or not EMAIL_NAME.fullmatch(name):
            raise ValueError(f"--email-name takes ID=name, with a name of lower case letters, digits, dots, dashes or underscores: {pair!r}")
        names[person_id.strip().upper()] = name
    return names


def create_sign_ins(client, people, ask_password, email_domain=DEFAULT_EMAIL_DOMAIN, say=print, email_names=None):
    """Ask a password for each person and save their sign-in; an empty password skips the person.

    Args:
        client: from admin_client (httpx.Client).
        people: who to create (iterable of SignIn).
        ask_password: takes a prompt and returns the typed password (callable).
        email_domain: each email is the person's id in lower case at this domain (str).
        say: shows one line of progress (callable).
        email_names: the name to use in the email instead of the id, by person id (dict[str, str] or None).
    Returns:
        None
    Raises:
        ValueError: if email_names names someone who is not in `people`; nothing is asked or saved then.
        SetupError: if Supabase refuses; sign-ins already saved stay saved.
    """
    people = list(people)
    email_names = email_names or {}
    unknown = sorted(set(email_names) - {person.person_id for person in people})
    if unknown:
        raise ValueError(f"--email-name names {', '.join(unknown)}, who is not among the sign-ins to create")
    for person in people:
        email = f"{email_names.get(person.person_id, person.person_id.lower())}@{email_domain}"
        prompt = f"Password for {email} ({person.description}), Enter to skip: "
        password = ask_password(prompt)
        while password and len(password) < MIN_PASSWORD_LENGTH:
            say(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
            password = ask_password(prompt)
        if not password:
            say(f"{email}: skipped")
            continue
        say(f"{email}: {save_sign_in(client, email, password, person)}")


def main():
    """Read the settings and create the sign-ins.

    Returns:
        None
    Raises:
        SystemExit: if a setting is wrong or Supabase refuses.
    """
    parser = argparse.ArgumentParser(description="Create the sign-ins in Supabase.")
    parser.add_argument("--email-domain", default=DEFAULT_EMAIL_DOMAIN, help="domain of the sign-in emails")
    parser.add_argument("--customers", nargs="+", metavar="ID", help="create these customers instead of the staff")
    parser.add_argument("--email-name", action="append", default=[], metavar="ID=name",
                        help="use this name in the person's email instead of the id, for example A06=demo")
    options = parser.parse_args()
    try:
        people = (customer_sign_ins(CsvClaimRepository(DATA_DIR), options.customers) if options.customers
                  else staff_sign_ins(load_accounts(DATA_DIR).values()))
        with admin_client(os.environ.get(ENV_SUPABASE_URL, ""), os.environ.get(ENV_SECRET_KEY, "")) as client:
            create_sign_ins(client, people, getpass.getpass, options.email_domain, email_names=parse_email_names(options.email_name))
    except (ValueError, SetupError, httpx.HTTPError) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
