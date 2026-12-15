"""Experiment 5: Mem0 (library) using free Gemini for both the LLM and the embeddings, storing vectors in Supabase pgvector.

Questions to answer (D09, long-term memory): does the Gemini + pgvector configuration work; can Mem0 extract "facts worth remembering"
from a Vietnamese conversation; does search find them again; are users separated by user_id; is the 768-dimension vector normalized;
can the SQLite history location be changed. Uses its own table rnd_mem0_test and drops it at the end; history goes to a temporary folder.
Run: python 05_mem0_gemini_pgvector.py   (needs SUPABASE_DB_URL, GEMINI_API_KEY)
"""
import math
import os
import tempfile
import time
from pathlib import Path

os.environ.setdefault("MEM0_TELEMETRY", "False")  # Mem0 sends anonymous stats to PostHog by default; turn off before import

import psycopg
from mem0 import Memory

from env_vars import require_env
from report import Report

LLM_MODEL = "gemini-3.1-flash-lite"
EMBEDDING_MODEL = "models/gemini-embedding-001"
EMBEDDING_DIMS = 768  # 3072 exceeds the 2,000-dimension limit of the HNSW index on the vector type (Supabase docs)
COLLECTION = "rnd_mem0_test"  # pgvector table name, dropped at the end


def public_tables(url):
    """List the tables in the public schema to compare before and after, detecting tables Mem0 left behind.

    Args:
        url: Supabase connection string (str).
    Returns:
        set[str]: the table names.
    """
    with psycopg.connect(url, autocommit=True) as conn:
        return {r[0] for r in conn.execute("select table_name from information_schema.tables where table_schema='public'").fetchall()}


def retry_when_busy(call, attempts=4, wait_seconds=10):
    """Call a function, retrying when Gemini reports temporary overload (503) or an exhausted free quota (429).

    Args:
        call: zero-argument function to call (callable).
        attempts: maximum number of tries (int, >= 1).
        wait_seconds: seconds to wait between tries, multiplied by the number of tries so far (int, >= 0).
    Returns:
        The result of call.
    Raises:
        Exception: the error of the last try, or immediately if the error is not 503/429/UNAVAILABLE.
    """
    for attempt in range(1, attempts + 1):
        try:
            return call()
        except Exception as ex:  # Mem0 wraps Gemini errors in LLMError, so detect by message content
            busy = any(k in str(ex) for k in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED"))
            if not busy or attempt == attempts:
                raise
            time.sleep(wait_seconds * attempt)


def main():
    """Add a Vietnamese memory through Mem0, search it back, check user separation, then clean up."""
    url, api_key = require_env("SUPABASE_DB_URL"), require_env("GEMINI_API_KEY")
    report = Report(f"Mem0 + Gemini ({LLM_MODEL}) + pgvector on Supabase")
    tables_before = public_tables(url)
    history_dir = tempfile.mkdtemp(prefix="mem0-history-")
    memory = None

    with report.step("Build Memory.from_config (Gemini LLM, Gemini embedder, pgvector, temporary history_db_path)") as s:
        config = {
            "llm": {"provider": "gemini", "config": {"model": LLM_MODEL, "api_key": api_key, "temperature": 0.1, "max_tokens": 1000}},
            "embedder": {"provider": "gemini", "config": {"model": EMBEDDING_MODEL, "api_key": api_key, "embedding_dims": EMBEDDING_DIMS}},
            "vector_store": {"provider": "pgvector", "config": {"connection_string": url, "collection_name": COLLECTION,
                                                                "embedding_model_dims": EMBEDDING_DIMS}},
            "history_db_path": str(Path(history_dir) / "history.db"),
        }
        memory = Memory.from_config(config)
        s["detail"] = "done"

    added = None
    with report.step("add(): extract a fact from a Vietnamese conversation") as s:
        # Vietnamese conversation on purpose: the product's input language
        messages = [{"role": "user", "content": "Tôi là adjuster Lan. Với claim va chạm nhẹ tôi thường giảm số đền 10% nếu gara không có hóa đơn VAT."},
                    {"role": "assistant", "content": "Đã ghi nhận thói quen của chị Lan."}]
        added = retry_when_busy(lambda: memory.add(messages, user_id="adjuster-lan"))
        results = added.get("results", []) if isinstance(added, dict) else added
        s["ok"], s["detail"] = bool(results), f"{len(results)} memories: {[r.get('memory') for r in results]}"

    with report.step("search(): ask again, expect the VAT memory") as s:
        found = memory.search("Chị Lan xử lý claim thiếu hóa đơn VAT thế nào?", filters={"user_id": "adjuster-lan"})
        items = found.get("results", []) if isinstance(found, dict) else found
        top = items[0]["memory"] if items else ""
        s["ok"], s["detail"] = ("VAT" in top or "invoice" in top.lower()), f"top1: {top!r}"  # Mem0 stores the memory in English

    with report.step("User separation: another user does not see Lan's memory") as s:
        other = memory.search("Thói quen giảm số đền", filters={"user_id": "adjuster-khac"})
        items = other.get("results", []) if isinstance(other, dict) else other
        s["ok"], s["detail"] = not items, f"{len(items)} results for the other user"

    with report.step(f"Stored vector has {EMBEDDING_DIMS} dimensions and is normalized?") as s:
        with psycopg.connect(url, autocommit=True) as conn:
            row = conn.execute(f"select vector_dims(vector), vector::text from {COLLECTION} limit 1").fetchone()
        vec = [float(x) for x in row[1].strip("[]").split(",")]
        norm = math.sqrt(sum(x * x for x in vec))
        s["ok"], s["detail"] = row[0] == EMBEDDING_DIMS, f"dims={row[0]}, vector length={norm:.3f} (1.000 means normalized; anything else means use cosine distance only, not the dot product)"

    with report.step("SQLite history is written to the temporary folder, not ~/.mem0") as s:
        files = [p.name for p in Path(history_dir).iterdir()]
        s["ok"], s["detail"] = "history.db" in files, f"files in the temporary folder: {files}"

    with report.step("Clean up: drop the test table, leave no extra tables") as s:
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(f"drop table if exists {COLLECTION}")
        extra = public_tables(url) - tables_before
        s["ok"], s["detail"] = not extra, f"extra tables: {sorted(extra)}"
    report.finish()


if __name__ == "__main__":
    main()
