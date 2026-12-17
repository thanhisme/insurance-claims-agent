"""Puts secrets kept in AWS Parameter Store into the environment, so no key is part of the server's configuration."""
import os

ENV_SECRET_PARAMETERS = "CLAIMS_SECRET_PARAMETERS"  # comma-separated parameter names, such as /claims-agent/GEMINI_API_KEY


def load_secret_parameters(environ=None, client=None):
    """Read the named parameters and set one environment variable for each, called like the last part of its name.

    Args:
        environ: mapping to read from and add to (MutableMapping[str, str] or None). None means os.environ.
        client: an SSM client (boto3 client or None). None makes one, which needs AWS credentials.
    Returns:
        None. Nothing happens when CLAIMS_SECRET_PARAMETERS is unset or empty.
    Raises:
        ValueError: if a parameter does not exist; the message holds names only, never values.
    """
    env = os.environ if environ is None else environ
    names = [name.strip() for name in env.get(ENV_SECRET_PARAMETERS, "").split(",") if name.strip()]
    if not names:
        return
    if client is None:
        import boto3  # imported here so a machine without AWS never loads it

        client = boto3.client("ssm")
    answer = client.get_parameters(Names=names, WithDecryption=True)
    if answer.get("InvalidParameters"):
        raise ValueError(f"Missing parameters: {', '.join(answer['InvalidParameters'])}")
    for parameter in answer["Parameters"]:
        env[parameter["Name"].rsplit("/", 1)[-1]] = parameter["Value"]
