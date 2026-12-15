"""Asks a chat model for an answer that must match a pydantic schema."""


class StructuredOutputError(Exception):
    """The model did not return an answer that fits the requested schema."""


def ask_structured(model, schema, messages):
    """Call the model once and return its answer as a schema instance.

    Args:
        model: a LangChain chat model that supports tools (BaseChatModel).
        schema: the pydantic class to fill (type[BaseModel]).
        messages: the conversation, for example [("system", "..."), ("user", "...")] (list).
    Returns:
        BaseModel: an instance of `schema`, already validated.
    Raises:
        StructuredOutputError: if the model returns nothing usable or breaks the schema's limits.
    """
    try:
        answer = model.with_structured_output(schema).invoke(messages)
    except ValueError as error:  # pydantic validation errors are ValueError subclasses
        raise StructuredOutputError(f"answer does not fit {schema.__name__}: {error}") from error
    if not isinstance(answer, schema):
        raise StructuredOutputError(f"model returned no {schema.__name__}")
    return answer
