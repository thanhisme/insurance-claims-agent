"""List prices of the models, to turn token counts into dollars."""
from collections import namedtuple

Price = namedtuple("Price", "input_per_million output_per_million")

# USD per million tokens, for prompts up to 100K tokens. Source: the Claude model table in the claude-api skill (cached 2026-11-03).
# Models that are not listed (the Gemini free tier, for one) have no known price here; their runs show tokens but no cost.
PRICES = {
    "claude-haiku-5-5": Price(0.10, 0.50),
    "claude-sonnet-5-5": Price(2.00, 10.00),
    "claude-opus-5-5": Price(4.00, 20.00),
}
TOKENS_PER_PRICE_UNIT = 1_000_000


def cost_usd(model_name, input_tokens, output_tokens):
    """Price a run's tokens at the list price of the model.

    Args:
        model_name: for example "claude-haiku-5-5" (str).
        input_tokens: tokens sent (int >= 0).
        output_tokens: tokens produced (int >= 0).
    Returns:
        float or None: dollars, or None when the model has no price in PRICES.
    """
    price = PRICES.get(model_name)
    if price is None:
        return None
    return (input_tokens * price.input_per_million + output_tokens * price.output_per_million) / TOKENS_PER_PRICE_UNIT
