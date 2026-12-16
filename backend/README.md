# Backend

Python 3.12 backend of the claims agent. Run commands from this folder.

1. Install: `uv sync --python 3.12`
2. Test (no network, no cost): `uv run pytest`
3. Choose the model with environment variables: `CLAIMS_LLM_PROVIDER` (`anthropic`, `gemini`, `fake`), `CLAIMS_LLM_MODEL`, `CLAIMS_LLM_TIMEOUT_SECONDS`, `CLAIMS_LLM_MAX_RETRIES`, `CLAIMS_LLM_MAX_OUTPUT_TOKENS`.
4. Cap one agent run with `CLAIMS_RUN_MAX_MODEL_CALLS` (default 8), `CLAIMS_RUN_MAX_TOOL_CALLS` (10), `CLAIMS_RUN_MAX_SECONDS` (90) and `CLAIMS_RUN_MAX_TOTAL_TOKENS` (40000, a stand-in for cost). A run that reaches a cap stops; `POST /claims/{id}/run-agent` then answers with `stop_reason` (`max_model_calls`, `max_tool_calls`, `max_seconds` or `max_total_tokens`) and no new proposal. A tool call past the cap is refused before its body runs. The time cap is checked before each model call, so a run can overshoot it by one model call.
5. Clause search (`search_policy`) uses `CLAIMS_EMBEDDING_PROVIDER`: `openrouter` (default; needs `OPENROUTER_API_KEY`, model `CLAIMS_EMBEDDING_MODEL`, default `nvidia/nemotron-3.5-embed-1b:free`), `hashing` (local, free, matches shared words only; for offline work) or `none` (the agent gets no search tool). The 28 clause vectors are made in one request on the first start and kept in `data/cache/clause_vectors.json` (`CLAIMS_EMBEDDING_CACHE`, not in git); the cache is made again when the model or a clause changes. Each search costs one request, and the free OpenRouter model allows 50 requests a day.
6. Reviewer-habit memory uses `CLAIMS_MEMORY`: `local` (default; habits are found in the past decisions at start and kept in the process), `mem0` (kept with Mem0 in the Postgres schema, table `reviewer_habits`; needs `CLAIMS_STORAGE=postgres`, `GEMINI_API_KEY` and `OPENROUTER_API_KEY`) or `none` (no suggestions). Habits are stored as written (no model rewrites them) and read back by garage without any search, so recalling costs no embedding request.
7. Guardrails: the customer's description is scanned for orders and requests for other people's data (GR1, GR2; keywords in `data/guardrail_keywords.json`). A hit only flags: `get_claim_details` shows `guardrail_flags`, the proposal's explanation says so, an audit event `guardrail_flagged` is written, and the claim still goes to a person. NeMo regex rails (`CLAIMS_NEMO_RAILS=off` turns them off) stop a typed message that gives an order or holds a 12-digit ID number before the model sees it, and replace an answer that holds one.
8. Eval and trace: every agent run is recorded in memory (model calls, tool calls, whether the gate blocked one, tokens, seconds, cost at list price when the model has one) and the API returns the totals in `trace`. To score the agent on the 62 claims of `data/eval/`: `CLAIMS_LLM_PROVIDER=gemini CLAIMS_LLM_MODEL=gemini-3.1-flash-lite uv run python -m claims_agent.evaluation run` (one result per claim saved in `data/cache/eval_runs/`, a stopped run continues when started again, 25 s pause between claims on the free tier, `--only CL-1002 ...` and `--limit N` to run a few, a paid provider is refused without `--allow-paid`), then `... evaluation report` prints the Markdown report without calling a model. Set `CLAIMS_EMBEDDING_PROVIDER=hashing` to keep the free clause-search quota. The free Gemini plan allows 500 requests a day for this model and one full run takes about 340, so run it once a day; a run that hit the limit is continued by starting it again (claims with an error are run again). The first baseline is in `docs/rnd/eval/baseline-gemini-3.1-flash-lite.md`.
9. Keys come only from the environment: `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, and `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` for traces.

Run the API (state lives in memory unless you choose Supabase below; free Gemini is used when you set the two model variables):

```
CLAIMS_LLM_PROVIDER=gemini CLAIMS_LLM_MODEL=gemini-3.1-flash-lite GEMINI_API_KEY=... \
  uv run uvicorn claims_agent.api.main:create_default_app --factory --port 8000
```

Keep the state in Supabase instead (survives restarts): add `CLAIMS_STORAGE=postgres` and `SUPABASE_DB_URL=<session pooler url>`. Tables are created on start in the schema `CLAIMS_DB_SCHEMA` (default `claims_app`). The conversation of each claim is saved there too (LangGraph checkpoint tables in the same schema); in memory it is lost on restart. Without `CLAIMS_STORAGE` nothing touches the database. The Postgres tests run only when `SUPABASE_DB_URL` is set; they use a temporary schema that is dropped afterwards.

Sign-in is chosen by `CLAIMS_SIGN_IN`. `header` (default, local development only) believes the header `X-Account-Id: A01` (or A02 to A05). `supabase` needs `SUPABASE_URL` and takes `Authorization: Bearer <access token>`: the token is checked with the project's public signing keys, the account is the `account_id` in the user's `app_metadata` (only an admin can set it), the role comes from that account, and `/accounts` is hidden. Never put a server reachable from the internet in `header` mode.

Then open http://localhost:8000/docs. Every call except `/health` needs a sign-in (in `header` mode `/accounts` also needs none). `CLAIMS_CORS_ORIGINS` lists the browser origins allowed to call it (default `http://localhost:3000`).

Endpoints: `GET /claims`, `POST /claims/{id}/run-agent`, `POST /claims/{id}/messages` (send `text`, up to 2000 characters), `GET /claims/{id}/conversation`, `GET /claims/{id}/events`, `GET /proposals`, `POST /proposals/{id}/approve` (send `amount` to modify), `POST /proposals/{id}/reject`.

Layout (`src/claims_agent/`):
- `config.py`: model settings from the environment, with the variable names and defaults as named constants.
- `roles.py`, `tool_names.py`, `decisions.py`: enums for roles, tool names, decisions and approver roles, so no code compares against a bare string.
- `identity.py`: who is calling.
- `llm/factory.py`: builds the chat model with timeout and retries.
- `llm/scripted_model.py`: fake model that replays prepared replies, for tests.
- `llm/structured_output.py`: asks the model for an answer that must fit a pydantic schema.
- `schemas.py`: `ClaimDecision`, the shape of the agent's proposal.
- `claims/policy_clauses.py` and `claims/proposal_citations.py`: the 28 clauses with the rule-to-clause links, and the clauses a proposal cites. The system adds the clauses of the deciding rule, of the payout rules that fired and the payout formula (DK-6.1); the model adds what it found with `search_policy`; an id that is not a clause is refused.
- `rag/`: `embedders.py` (OpenRouter and a local hashing stand-in), `clause_index.py` (vector search with the cache file), `settings.py`, `clause_search.py`; `tools/search_policy.py` is the tool, whose clause texts come back marked as quotes, not instructions.
- `memory/`: `decision_history.py` reads past decisions where a person lowered the proposal; `habit_mining.py` finds the garages where the cut is a steady share of the labour cost (at least 3 claims, within 2 points of each other); `habit_memory.py` and `mem0_habit_memory.py` keep habits per garage; `adjustment_suggestion.py` turns a habit into a suggestion with the money worked out by code; `build_habit_memory.py` and `settings.py` choose and fill the store. `tools/get_adjustment_suggestion.py` is the tool; the proposal's explanation also gets a line with the suggestion, and its amount stays the computed payout.
- `guardrails/`: `description_scan.py` (GR1 and GR2 flags) and `nemo_rails.py` (NeMo middleware with workarounds for two faults of NeMo 0.25.0; config in `nemo_config/`).
- `agent/conversation.py`: each claim is one conversation thread (`claim:<id>`); reads it back for the screen, closes tool calls a killed run left open, and keeps one lock per claim. `agent/message_text.py` reads the text of a message.
- `agent/run_limits.py` and `agent/limit_middleware.py`: the caps of one run and the middleware that enforces them and names the cap that ended the run.
- `storage/`: where state lives. `settings.py` reads the variables; `stores.py` builds either the in-memory stores or the Postgres ones (`postgres_*.py`, one per store; `database.py` is the connection pool; `schema.sql` the tables).
- `observability.py`: Langfuse tracing, on only when its keys are set.
- `run_trace/`: `usage.py` is what one run used and `usage_recording.py` stores it when the run ends, also when it fails (kept by `in_memory_usage_log.py` or `storage/postgres_usage_log.py`); `recorder.py` is the callback that notes each model and tool call of a run (a tool run inside another tool run, such as the gate around a tool, counts once), `trace.py` holds the steps and totals, `pricing.py` the list prices.
- `evaluation/`: `eval_cases.py` reads the expected answers, `observed_outcome.py` reduces a run to facts, `scoring.py` checks one claim, `summary.py` adds up by decision, case type and rule against the targets, `report_markdown.py` writes the report, `case_runner.py` and `run_eval.py` run the claims (fresh stores for each), `result_store.py` keeps the results file, `__main__.py` is the command line.
- `claims/payout.py`: the payout formula (R03, R04, R08, R09) as a pure function; `claims/repository.py` is how tools read claims and `claims/csv_repository.py` reads the sample CSV tables.
- `tools/read_tools.py`: the read tools `get_claim_details`, `check_claim_validity` and `calculate_payout`.
- `tools/auto_approve_claim.py`: approves a small clean claim and has the system pay it; code checks every condition (validity, no fraud signal, text not flagged, amount at most the auto-approve limit).
- `claims/fraud_signals.py`: F1 to F3 computed from records, F4 taken from the model, and the routing by the number of signals; the tool `check_fraud_signals` shows it, `submit_for_approval` refuses a claim that must be flagged, and `flag_fraud` takes the signals from the records.
- `claims/customer_profile.py` and `tools/get_customer_profile.py`: the customer behind a claim and the history of their other claims, with phone and national ID masked.
- `claims/validity.py`: the rules that reject a claim or ask for more information (R01, R02, R05, R06, R07, R10, R13) as pure functions; `tools/proposal_basis.py` is what `submit_for_approval` uses to refuse a decision the rules contradict and to take the main rule from the code.
- `claims/audit_log.py`, `claims/in_memory_audit_log.py`: the audit trail (event types, event, where to write) and a list-backed version for development.
- `tools/request_more_info.py`, `tools/flag_fraud.py`, `tools/submit_for_approval.py`: one write tool per file. `request_more_info` records an `info_requested` event (nothing is sent to the customer yet); `flag_fraud` sets the fraud flag and records an event, and is safe to repeat; `submit_for_approval` queues a proposal whose amount and approver are computed by code. `tools/clock.py` is the time source.
- `claims/approval_queue.py`, `claims/in_memory_approval_queue.py`, `claims/approval_routing.py`: proposals waiting for a person (and their decisions), a list-backed version, and the rule that derives the approver role.
- `claims/review_service.py`, `claims/review_decision.py`, `claims/review_errors.py`: the reviewer side. A person approves, rejects (with a reason) or modifies the amount of a waiting proposal; role, assignment and approval limit are checked, and each decision is recorded as a `human_decision` event. This is code for the interface, not a tool of the model.
- `claims/fraud_signals.py`: the fraud signal codes F1 to F4.
- `tools/issue_payment.py`, `claims/payment_ledger.py`, `claims/in_memory_payment_ledger.py`, `claims/payment_result.py`: paying a claim. The tool pays only the amount a person approved, exactly as approved, and the ledger allows one payment per claim (a second attempt returns `already_paid`). The model is never given this tool.
- `claims/payment_service.py`: the system's step after an approval. It reads the stored decision, runs `issue_payment` as the `SYSTEM` identity through the gate (fraud flag G03, role G01, limits G02/G07), and returns a `PaymentResult`. The API calls it when a person approves.
- `tools/guarded_tools.py`: all tools wrapped by the gate for one signed-in caller.
- `agent/tool_agent.py`, `agent/prompts.py`: the LangChain agent (model + tools) and its instructions. No loop limits yet.
- `agent/claim_session.py`: one agent run on one claim. `accounts.py`: the people who can sign in (from the sample adjusters table).
- `api/`: the FastAPI app. `app.py` builds it, `main.py` starts it on the sample data, `auth.py` finds the caller (`supabase_tokens.py` checks an access token, `sign_in_settings.py` chooses the mode), `routes_*.py` hold the endpoints, `converters.py` and `schemas.py` the response shapes.
- `streaming/`: the live events of a run for `POST /claims/{id}/run-agent/stream` (server-sent events). `run_events.py` names the events, `event_callback.py` turns model and tool callbacks into events (only results that have passed the gate), `event_stream.py` runs the agent in a thread and writes the stream, with a keep-alive while it is silent. A closed browser tab does not stop the run.
- `dashboard/`: the figures of `GET /dashboard`, computed from the stores with one read each, over the claims the caller may see. `claim_status.py` says where a claim stands now, `decision_figures.py` counts how claims were decided, `summary.py` gathers both with the queue and the guardrail flags, `visible_claims.py` lists the claims the caller may see with their status, `usage_figures.py` adds up AI use per day.
- `copilot/`: the Q&A assistant behind `POST /copilot/ask`. `copilot_tools.py` has its only three tools (dashboard figures, one claim's summary, filtering the claim list), all read-only and behind the gate; `copilot_prompt.py` the instructions and the page the person is on; `ask_copilot.py` one question, with no memory between questions.
- `gate/policy_gate.py`: rules G01 to G07 as one pure function.
- `gate/outcomes.py`, `gate/limits.py`, `gate/tool_groups.py`: gate outcomes and rule ids, numeric limits, and tool groups.
- `gate/claim_directory.py`: how the gate looks up a claim's assignment and fraud flag.
- `gate/session_guard.py`: caller identity, recorded approvals and the per-session write count.
- `gate/tool_guard.py`: wraps a tool so its body runs only when the gate allows it.
- `gate/redaction.py`: masks phone and national ID in a customer profile.
