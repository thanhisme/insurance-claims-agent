"""G06: hide personal data in a customer profile before the model sees it."""

PHONE_FIELD = "phone"  # keys of the customer record that hold personal data
NATIONAL_ID_FIELD = "national_id"
MASKED_FIELDS = frozenset({PHONE_FIELD, NATIONAL_ID_FIELD})
MASK_CHARACTER = "*"
VISIBLE_TAIL = 3  # how many trailing characters stay readable


def mask_value(value):
    """Replace every character except the last three with the mask character.

    Args:
        value: the text to hide, for example "0900000001" (str).
    Returns:
        str: "*******001" for the example; a value of three characters or fewer is fully masked.
    """
    text = str(value)
    if len(text) <= VISIBLE_TAIL:
        return MASK_CHARACTER * len(text)
    return MASK_CHARACTER * (len(text) - VISIBLE_TAIL) + text[-VISIBLE_TAIL:]


def redact_customer_profile(profile):
    """Return a copy of a customer profile with phone and national_id masked.

    Args:
        profile: the customer record (dict[str, str]).
    Returns:
        dict[str, str]: same keys; the masked fields are replaced, the input is not changed.
    """
    return {key: (mask_value(value) if key in MASKED_FIELDS and value else value) for key, value in profile.items()}
