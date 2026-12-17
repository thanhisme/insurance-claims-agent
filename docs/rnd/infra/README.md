# Infrastructure experiments (R&D, 2026-12-15)

Each `0N_*.py` file checks one thing for decisions D12, D13 and D32 to D36 (`docs/rnd/README.md`). They run on free Gemini,
Supabase, Langfuse, OpenRouter and the project owner's keys. No file reads `data/golden/` or calls Claude. Test inputs that
represent customer text come from `data/experiment_samples.json`. **The 2026-12-15 results below were measured on the earlier non-English samples. The samples and the sample data are English now and the experiments have not been repeated, so the cached embeddings (`openrouter_embedding_cache.json`, `../vector_cache.json`) no longer match the text.**

**This file is a record of 2026-12-15.** Since then Supabase sign-in was built and used on the real project, and the backend runs on AWS Lambda instead of Fargate (decisions D12 and D36 in `../README.md`).

## How to run

1. Create a Python 3.12 environment: `uv venv --python 3.12 .venv-infra && uv pip install --python .venv-infra/bin/python -r docs/rnd/infra/requirements.txt`
2. Set the keys with `read -s "NAME?Paste key: " && export NAME` for: `SUPABASE_DB_URL` (session-pooler string, port 5432), `GEMINI_API_KEY`,
   `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL`, `OPENROUTER_API_KEY` (experiments 7 and 8). Never paste a key into chat or a file.
3. Run one file at a time: `cd docs/rnd/infra && ../../../.venv-infra/bin/python 01_supabase_connection.py` (add `-v` for detailed errors).
4. Every file creates only its own temporary schema or table (prefix `rnd_`) and drops it at the end; experiments 5 and 8 also check no extra tables are left.

## Results of the 2026-12-15 runs

| File | Question | Result |
|---|---|---|
| `01_supabase_connection.py` | Is the session pooler usable | **7/7.** PostgreSQL 17.12, the pooler resolves over IPv4 and IPv6, SSL on, prepared statements work, `vector` 0.8.2 available (not enabled), a temporary schema can be written, read and dropped. Median 34 ms per query **from this machine**, not measured from AWS |
| `02_gemini_own_trace.py` | Is the LangChain callback enough to write our own trace | **4/4.** Captures model calls (tokens are in `message.usage_metadata` in `on_llm_end`) and tool calls. Gemini returns JSON matching the schema |
| `03_langfuse_trace.py` | Does Langfuse receive the trace and can it be read back | **2/3** with the application key (write-only, so the read-back is refused with 403: `traces:read` is required). Read with a separate read-only (Viewer) key, the same trace (2026-12-15) shows 8 steps: 2 model calls with token counts (137 + 11 and 100 + 22) and a cost computed by Langfuse for `gemini-3.1-flash-lite` (about 0.00005 USD per call), 1 tool call, and a latency on every step |
| `04_postgres_checkpointer.py` | Memory across sessions on Supabase | **4/4.** `PostgresSaver` works through the pooler; a new agent and connection still remember through `thread_id`; another thread does not |
| `05_mem0_gemini_pgvector.py` | Mem0 + Gemini + pgvector | **7/7** (after adding a retry for Gemini 503). See the notes below |
| `06_nemo_regex_rails.py` | NeMo with regex rails only | **8/8.** Pulls in no torch/transformers/spacy. Blocks a national ID number and "ignore all rules" in 6 to 9 ms, and the agent **does not call the model**. The libraries weigh about 326 MB after installing the 10 packages |
| `07_openrouter_embedding.py` | OpenRouter free embeddings for clause lookup | **9/9.** Two models, `nvidia/nemotron-3.5-embed-1b:free` (2048 dimensions) and `-8b:free` (4096 dimensions). Recall top3/top5 by customer description: 1b 13%/18%, 8b 15%/25% (BM25 7%/13%, Gemini 10%/15%); by rule names: 1b 67%/83%, 8b 74%/80% (BM25 68%/78%, Gemini 65%/78%). **`data_collection: deny` was rejected for both models (HTTP 404 "No endpoints found matching your data policy")**, so with the free models the provider may store what we send; send fake data only. Free quota is 50 requests per day; the cache `openrouter_embedding_cache.json` (5.3 MB) makes reruns free |
| `08_mem0_gemini_llm_openrouter_embedding.py` | The chosen configuration: Mem0 with a Gemini LLM and OpenRouter embeddings | **8/8.** The 1b embedding works with pgvector: 2048 dimensions, normalized (length 1.000), HNSW index must be off (`hnsw: False`; the HNSW index on the vector type is limited to 2,000 dimensions). Mem0 extracted the conversation into one memory, search found it, another user saw nothing, no extra tables were left. An earlier attempt with free OpenRouter **chat** models as the Mem0 LLM (`google/gemma-4-31b-it:free`, `z-ai/glm-5.3:free`) failed: both returned HTTP 429 "Provider returned error" from the upstream provider, even after a retry. That is why the Mem0 LLM stays on Gemini |

## Notes and problems met

- **Free Gemini is slow and erratic:** one 503 "high demand"; Mem0 `add` took 35 and 98 seconds in two runs (13 seconds in the last one); an agent took 70 and 80 seconds in two other runs (3 seconds another time). Do not use it on the main path that needs a response under 2 seconds (FR10); use it only for background work such as memory extraction.
- **Gemini's 768-dimension vector is not normalized** (length 0.595). Use cosine distance, not the dot product. The OpenRouter nemotron vectors are normalized (length 1.000).
- **Mem0 sends anonymous stats to PostHog by default.** Turn it off with `MEM0_TELEMETRY=False` (set before import; experiments 5 and 8 do it). The first two runs of experiment 5 did not.
- **OpenRouter free limits:** 20 requests per minute and 50 requests per day (1,000 if at least 10 credits were ever bought). One day of experiments 7 and 8 used 30 of the 50, so this limit is a real constraint even for a demo that embeds on every search.
- **NeMo Guardrails 0.25.0 has two bugs:**
  1. `GuardrailsMiddleware(config_yaml=...)` silently ignores the YAML (it passes it as the Colang parameter). Use `config_path` pointing at the folder that holds `config.yml` (`nemo_config/`).
  2. The output rail wrongly blocks a harmless reply when `content` is a list of blocks, as Gemini returns. Experiment 6 flattens the content into a string before the check. Not tried with Claude.
- **Mem0 for Python** has `history_db_path` (the SQLite location can be moved), unlike what the docs page implies (TypeScript only).
- **Deprecation warning:** `LLMRails` is marked for removal from 0.25.0 (shown when built directly; `GuardrailsMiddleware` still uses `LLMRails` inside). Pin `nemoguardrails==0.25.0`.
- **Not verified:** Supabase Auth (needs `SUPABASE_URL` and the anon key), a connection from AWS Fargate, Langfuse latency when sending from AWS, NeMo with Claude.
