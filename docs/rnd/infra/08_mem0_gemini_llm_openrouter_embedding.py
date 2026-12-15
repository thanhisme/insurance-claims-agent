"""Experiment 8: Mem0 (library) with a Gemini LLM, OpenRouter embeddings and pgvector on Supabase.

This is the configuration the project owner chose on 2026-12-15 (Gemini for the Mem0 LLM, OpenRouter for embeddings).
Questions: does Mem0 work with an OpenRouter embedder; does a 2048-dimension vector (above the 2,000-dimension limit of
the HNSW index on the vector type) store and search correctly with the index off; are memories extracted from Vietnamese
correct; are users separated by user_id. An earlier run with free OpenRouter chat models as the Mem0 LLM failed with
HTTP 429 from the upstream provider (two models tried), which is why the LLM stays on Gemini.
Stops early if fewer than MIN_FREE_REQUESTS free OpenRouter requests are left today.
Uses its own table rnd_mem0_openrouter and drops it at the end.
Run: python 08_mem0_gemini_llm_openrouter_embedding.py   (needs SUPABASE_DB_URL, GEMINI_API_KEY, OPENROUTER_API_KEY)
"""
import importlib
import math
import os
import tempfile
from pathlib import Path

os.environ.setdefault("MEM0_TELEMETRY", "False")  # Mem0 sends anonymous stats to PostHog by default; turn off before import

import psycopg
from mem0 import Memory

from env_vars import require_env
from report import Report

mem0_gemini_test = importlib.import_module("05_mem0_gemini_pgvector")  # reuse public_tables and retry_when_busy
openrouter_embedding_test = importlib.import_module("07_openrouter_embedding")  # reuse free_requests_left

LLM_MODEL = "gemini-3.1-flash-lite"
EMBEDDING_MODEL = "nvidia/nemotron-3.5-embed-1b:free"
EMBEDDING_DIMS = 2048  # real size of the 1b model, measured in experiment 7
COLLECTION = "rnd_mem0_openrouter"  # pgvector table name, dropped at the end
MIN_FREE_REQUESTS = 15  # this experiment uses about 8 requests


def main():
    """Add a Vietnamese memory through Mem0, search it back, check user separation, then clean up."""
    url = require_env("SUPABASE_DB_URL")
    gemini_key, openrouter_key = require_env("GEMINI_API_KEY"), require_env("OPENROUTER_API_KEY")
    report = Report(f"Mem0 + Gemini LLM ({LLM_MODEL}) + OpenRouter embeddings ({EMBEDDING_MODEL}) + pgvector on Supabase")

    with report.step("Enough free OpenRouter requests left today") as s:
        quota = openrouter_embedding_test.free_requests_left()
        s["ok"] = quota.get("remaining", 0) >= MIN_FREE_REQUESTS
        s["detail"] = f"{quota.get('remaining')}/{quota.get('limit')} left (need at least {MIN_FREE_REQUESTS})"
    if not all(row[1] for row in report.rows):
        report.finish()  # exits with code 1, no further calls so no free requests are wasted

    tables_before = mem0_gemini_test.public_tables(url)
    history_dir = tempfile.mkdtemp(prefix="mem0-history-")
    retry = mem0_gemini_test.retry_when_busy
    memory = None

    with report.step("Build Memory.from_config (Gemini LLM, OpenAI-compatible embedder pointed at OpenRouter, pgvector without index)") as s:
        config = {
            "llm": {"provider": "gemini", "config": {"model": LLM_MODEL, "api_key": gemini_key, "temperature": 0.1, "max_tokens": 1000}},
            "embedder": {"provider": "openai", "config": {"model": EMBEDDING_MODEL, "api_key": openrouter_key,
                                                          "openai_base_url": "https://openrouter.ai/api/v1"}},
            "vector_store": {"provider": "pgvector", "config": {"connection_string": url, "collection_name": COLLECTION,
                                                                "embedding_model_dims": EMBEDDING_DIMS, "hnsw": False}},
            "history_db_path": str(Path(history_dir) / "history.db"),
        }
        memory = Memory.from_config(config)
        s["detail"] = "done"

    with report.step("add(): extract a fact from a Vietnamese conversation") as s:
        # Vietnamese conversation on purpose: the product's input language
        messages = [{"role": "user", "content": "Tôi là adjuster Lan. Với claim va chạm nhẹ tôi thường giảm số đền 10% nếu gara không có hóa đơn VAT."},
                    {"role": "assistant", "content": "Đã ghi nhận thói quen của chị Lan."}]
        added = retry(lambda: memory.add(messages, user_id="adjuster-lan"))
        results = added.get("results", []) if isinstance(added, dict) else added
        s["ok"], s["detail"] = bool(results), f"{len(results)} memories: {[r.get('memory') for r in results]}"

    with report.step("search(): ask again, expect the VAT memory") as s:
        found = retry(lambda: memory.search("Chị Lan xử lý claim thiếu hóa đơn VAT thế nào?", filters={"user_id": "adjuster-lan"}))
        items = found.get("results", []) if isinstance(found, dict) else found
        top = items[0]["memory"] if items else ""
        s["ok"], s["detail"] = ("VAT" in top or "invoice" in top.lower()), f"top1: {top!r}"  # Mem0 stores the memory in English

    with report.step("User separation: another user does not see Lan's memory") as s:
        other = retry(lambda: memory.search("Thói quen giảm số đền", filters={"user_id": "adjuster-khac"}))
        items = other.get("results", []) if isinstance(other, dict) else other
        s["ok"], s["detail"] = not items, f"{len(items)} results for the other user"

    with report.step(f"Stored vector has {EMBEDDING_DIMS} dimensions and is normalized?") as s:
        with psycopg.connect(url, autocommit=True) as conn:
            row = conn.execute(f"select vector_dims(vector), vector::text from {COLLECTION} limit 1").fetchone()
        vec = [float(x) for x in row[1].strip("[]").split(",")]
        norm = math.sqrt(sum(x * x for x in vec))
        s["ok"], s["detail"] = row[0] == EMBEDDING_DIMS, f"dims={row[0]}, vector length={norm:.3f} (anything but 1 means use cosine distance only)"

    with report.step("Clean up: drop the test table, leave no extra tables") as s:
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(f"drop table if exists {COLLECTION}")
        extra = mem0_gemini_test.public_tables(url) - tables_before
        s["ok"], s["detail"] = not extra, f"extra tables: {sorted(extra)}"

    with report.step("Free OpenRouter requests left after the experiment") as s:
        after = openrouter_embedding_test.free_requests_left()
        s["detail"] = f"{after.get('remaining')}/{after.get('limit')} left"
    report.finish()


if __name__ == "__main__":
    main()
