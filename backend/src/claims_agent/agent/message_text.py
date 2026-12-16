"""Reading the text of a chat message."""


def message_text(message):
    """Get the plain text of a message, whether the provider returned a string or a list of content blocks.

    Args:
        message: a LangChain message (BaseMessage).
    Returns:
        str: the text, blocks joined; empty string when there is none.
    """
    content = message.content
    if isinstance(content, str):
        return content
    return "".join(block.get("text", "") for block in content if isinstance(block, dict))
