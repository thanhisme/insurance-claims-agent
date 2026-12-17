"""Reading secrets from Parameter Store, against a pretend client."""
import pytest

from claims_agent.secret_parameters import ENV_SECRET_PARAMETERS, load_secret_parameters


class PretendStore:
    """Answers get_parameters from a dict.

    Args:
        values: parameter name to value (dict[str, str]).
    """

    def __init__(self, values):
        self.values, self.asked = values, []

    def get_parameters(self, Names, WithDecryption):
        """Return the known parameters and name the unknown ones, as SSM does."""
        self.asked.append((Names, WithDecryption))
        return {"Parameters": [{"Name": n, "Value": self.values[n]} for n in Names if n in self.values],
                "InvalidParameters": [n for n in Names if n not in self.values]}


def test_each_parameter_becomes_a_variable_named_like_its_last_part():
    environ = {ENV_SECRET_PARAMETERS: "/claims-agent/GEMINI_API_KEY, /claims-agent/SUPABASE_DB_URL"}
    store = PretendStore({"/claims-agent/GEMINI_API_KEY": "g", "/claims-agent/SUPABASE_DB_URL": "d"})
    load_secret_parameters(environ, store)
    assert environ["GEMINI_API_KEY"] == "g" and environ["SUPABASE_DB_URL"] == "d"
    assert store.asked[0][1] is True


def test_nothing_is_asked_without_the_variable():
    store = PretendStore({})
    load_secret_parameters({}, store)
    assert store.asked == []


def test_a_missing_parameter_stops_the_start():
    with pytest.raises(ValueError, match="/claims-agent/NONE"):
        load_secret_parameters({ENV_SECRET_PARAMETERS: "/claims-agent/NONE"}, PretendStore({}))
