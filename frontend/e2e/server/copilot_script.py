"""What the fake model says to the read-only assistant in the browser tests.

It picks the tool from the question, then words the answer from what the tool really returned, so the test sees the
assistant's tools, its access checks and the page, not canned text.
"""
import json
import re

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from claims_agent.copilot.copilot_prompt import COPILOT_PROMPT
from claims_agent.llm.scripted_model import tool_call_reply
from claims_agent.tool_names import ToolName

CLAIM_ID_PATTERN = re.compile(r"CL-\d+")
LONGEST_WAITING_QUESTION = "waited longest"
FRAUD_QUESTION = "flagged as fraud"
SUMMARY_QUESTION = "Summarize"
NOTHING_WAITING_ANSWER = "No claim is waiting for approval."


def is_assistant_run(messages):
    """Tell the assistant's run from the claim agent's, by the instructions at the start.

    Args:
        messages: the conversation sent to the model (list[BaseMessage]).
    Returns:
        bool: True when the first message is the assistant's instructions.
    """
    return bool(messages) and isinstance(messages[0], SystemMessage) and COPILOT_PROMPT in str(messages[0].content)


def next_assistant_message(messages):
    """Choose the model's next message: a tool call first, then the answer once a tool has answered.

    Args:
        messages: the conversation so far (list[BaseMessage]); the first is the assistant's instructions.
    Returns:
        AIMessage: a tool call, or the final answer.
    Raises:
        ValueError: the question is one the browser tests do not use.
    """
    last_question = max(i for i, message in enumerate(messages) if isinstance(message, HumanMessage))
    question = str(messages[last_question].content)
    tool_results = [message for message in messages[last_question + 1:] if isinstance(message, ToolMessage)]
    if tool_results:
        return AIMessage(content=_answer(question, str(tool_results[-1].content)))
    name, arguments = _tool_call(question, str(messages[0].content))
    return tool_call_reply(name, arguments)


def _tool_call(question, instructions):
    """Pick the tool and its arguments for a question.

    Args:
        question: what the person typed (str).
        instructions: the assistant's instructions, which name the claim open on the page (str).
    Returns:
        tuple: the tool name (ToolName) and its arguments (dict).
    Raises:
        ValueError: the question is one the browser tests do not use.
    """
    if LONGEST_WAITING_QUESTION in question:
        return ToolName.GET_DASHBOARD_FIGURES, {}
    if FRAUD_QUESTION in question:
        return ToolName.FILTER_CLAIMS, {"fraud_flagged": True}
    if SUMMARY_QUESTION in question:
        claim_id = CLAIM_ID_PATTERN.search(question) or CLAIM_ID_PATTERN.search(instructions)
        return ToolName.GET_CLAIM_SUMMARY, {"claim_id": claim_id.group()}
    raise ValueError(f"The test server has no script for the question: {question}")


def _answer(question, tool_text):
    """Word the answer from what the tool returned.

    Args:
        question: what the person typed (str).
        tool_text: the tool's result as the model reads it: JSON, or plain text when the tool refused (str).
    Returns:
        str: the answer; a refusal is quoted as it is, so the test sees exactly what the model was told.
    """
    try:
        result = json.loads(tool_text)
    except json.JSONDecodeError:
        return f"The tool said: {tool_text}"
    if LONGEST_WAITING_QUESTION in question:
        queue = result["longest_waiting"]
        return f"{queue[0]['claim_id']} has waited longest, for {queue[0]['waiting_for']}." if queue else NOTHING_WAITING_ANSWER
    if FRAUD_QUESTION in question:
        return f"{result['total']} claims flagged as fraud are on the page."
    return f"{result['details']['claim_id']} is {result['status']}, assigned to {result['assigned_to']}."
