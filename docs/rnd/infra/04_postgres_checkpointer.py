"""Experiment 4: store a LangChain agent's multi-session conversation in Supabase with PostgresSaver (free Gemini).

Questions to answer: does PostgresSaver work through the session pooler; does a new agent (as after a container restart)
remember the earlier conversation through thread_id. Uses its own temporary schema and drops it at the end.
Run: python 04_postgres_checkpointer.py   (needs SUPABASE_DB_URL, GEMINI_API_KEY)
"""
import psycopg
from langchain.agents import create_agent
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row

from env_vars import require_env
from report import Report

MODEL = "gemini-3.1-flash-lite"
TEST_SCHEMA = "rnd_experiment_ckpt"  # temporary schema, dropped at the end


def open_connection(url):
    """Open a connection of the kind PostgresSaver needs, pointed at the temporary schema.

    Args:
        url: session-pooler connection string (str).
    Returns:
        psycopg.Connection: autocommit on, dict_row, search_path = the temporary schema.
    """
    conn = psycopg.connect(url, autocommit=True, row_factory=dict_row, connect_timeout=15)
    conn.execute(f"set search_path to {TEST_SCHEMA}")
    return conn


def text_of(message):
    """Get the text part of a message (Gemini returns content as a list of blocks).

    Args:
        message: a LangChain message.
    Returns:
        str: the text content.
    """
    return message.text if hasattr(message, "text") and isinstance(message.text, str) else str(message.content)


def main():
    """Make two calls with two different agents on the same thread_id and check memory."""
    url = require_env("SUPABASE_DB_URL")
    report = Report("PostgresSaver on Supabase: memory across sessions")
    llm = ChatGoogleGenerativeAI(model=MODEL, google_api_key=require_env("GEMINI_API_KEY"), max_retries=1)
    config = {"configurable": {"thread_id": "rnd-thread-1"}}

    admin = psycopg.connect(url, autocommit=True)
    admin.execute(f"drop schema if exists {TEST_SCHEMA} cascade")
    admin.execute(f"create schema {TEST_SCHEMA}")
    try:
        with report.step("Create the checkpoint tables (setup)") as s:
            with open_connection(url) as conn:
                PostgresSaver(conn).setup()
            tables = [r[0] for r in admin.execute("select table_name from information_schema.tables where table_schema=%s order by 1", (TEST_SCHEMA,)).fetchall()]
            s["ok"], s["detail"] = bool(tables), f"tables: {tables}"

        with report.step("Turn 1: say a name") as s:
            with open_connection(url) as conn:
                agent = create_agent(llm, [], system_prompt="Answer very briefly.", checkpointer=PostgresSaver(conn))
                result = agent.invoke({"messages": [("user", "Tên tôi là Lan. Hãy nhớ.")]}, config)  # Vietnamese input on purpose
                s["detail"] = f"answer: {text_of(result['messages'][-1])[:60]!r}"

        with report.step("Turn 2: a NEW agent and connection, same thread_id, ask the name again") as s:
            with open_connection(url) as conn:
                agent = create_agent(llm, [], system_prompt="Answer very briefly.", checkpointer=PostgresSaver(conn))
                result = agent.invoke({"messages": [("user", "Tên tôi là gì?")]}, config)
                answer = text_of(result["messages"][-1])
                s["ok"], s["detail"] = "Lan" in answer, f"answer: {answer[:60]!r}"

        with report.step("Another thread does not see thread 1's memory") as s:
            with open_connection(url) as conn:
                agent = create_agent(llm, [], system_prompt="Answer very briefly.", checkpointer=PostgresSaver(conn))
                result = agent.invoke({"messages": [("user", "Tên tôi là gì? Nếu chưa biết thì nói 'chưa biết'.")]},
                                      {"configurable": {"thread_id": "rnd-thread-2"}})
                answer = text_of(result["messages"][-1])
                s["ok"], s["detail"] = "Lan" not in answer, f"answer: {answer[:60]!r}"
    finally:
        admin.execute(f"drop schema if exists {TEST_SCHEMA} cascade")
        admin.close()
    report.finish()


if __name__ == "__main__":
    main()
