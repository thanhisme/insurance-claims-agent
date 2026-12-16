"""RunLimits: validation and the CLAIMS_RUN_* variables."""
import pytest

from claims_agent.agent.run_limits import RunLimits, load_run_limits


def test_defaults_without_any_variable():
    assert load_run_limits({}) == RunLimits()


def test_variables_override_the_defaults():
    limits = load_run_limits({"CLAIMS_RUN_MAX_MODEL_CALLS": "4", "CLAIMS_RUN_MAX_TOOL_CALLS": "6",
                              "CLAIMS_RUN_MAX_SECONDS": "30.5", "CLAIMS_RUN_MAX_TOTAL_TOKENS": "9000"})
    assert limits == RunLimits(max_model_calls=4, max_tool_calls=6, max_seconds=30.5, max_total_tokens=9000)


@pytest.mark.parametrize("field", ["max_model_calls", "max_tool_calls", "max_seconds", "max_total_tokens"])
def test_a_cap_below_its_minimum_is_refused(field):
    with pytest.raises(ValueError, match=field):
        RunLimits(**{field: 0})


def test_a_non_number_is_refused():
    with pytest.raises(ValueError):
        load_run_limits({"CLAIMS_RUN_MAX_SECONDS": "soon"})


def test_the_graph_backstop_is_above_what_the_model_call_cap_needs():
    limits = RunLimits(max_model_calls=8)
    assert limits.graph_step_backstop() > 3 * 8 and limits.graph_step_backstop(2) > 5 * 8
