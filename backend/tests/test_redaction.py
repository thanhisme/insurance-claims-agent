"""Tests of masking personal data."""
from claims_agent.gate.redaction import mask_value, redact_customer_profile


def test_only_the_last_three_characters_stay_visible():
    assert mask_value("0900000001") == "*******001"


def test_short_values_are_fully_masked():
    assert mask_value("ab") == "**"


def test_profile_is_copied_not_changed():
    original = {"phone": "0900000001", "national_id": "000000000001", "city": "Hà Nội"}
    masked = redact_customer_profile(original)
    assert masked["city"] == "Hà Nội" and masked["phone"].endswith("001") and original["phone"] == "0900000001"


def test_empty_value_stays_empty():
    assert redact_customer_profile({"phone": ""})["phone"] == ""
