# Insurance Claims Agent

A demo AI agent for motor-vehicle insurance claims: it reads a claim, checks it against the policy and the rules, and proposes what to do, while a person decides every large payment. It shows RAG through tools, Approve / Reject / Modify review, saved conversations, memory, a policy gate, guardrails, evaluation, tracing, live streaming, a work queue, reports and a read-only assistant. All data is made up and no real money moves.

- App: https://insurance-claims-agent.vercel.app (sign-in needed)
- User guide, no sign-in needed: https://insurance-claims-agent.vercel.app/guide

## How it is put together

```
web page (Next.js, on Vercel)  ->  API (FastAPI + LangChain, one AWS Lambda)  ->  Supabase (sign-in, Postgres with pgvector)
                                                        |
                                                        +-> Gemini (model), OpenRouter (clause search)
```

The claim data is read from `data/csv/`; what happens in the app (proposals, decisions, payments, conversations, audit) and the vectors of the policy clauses are saved in Postgres.

## Run it on your machine

1. Backend on port 8000: see `backend/README.md`.
2. Web page on port 3000: see `frontend/README.md`.
3. Deploying: the `deploy` workflow on GitHub, started by hand, puts the API and then the web page online. Its setup and the steps from your own machine are in `infra/terraform/README.md` (API) and `frontend/README.md` (web page).

## Reading order

1. `docs/business-requirements.md`: the problem and requirements; section 14 says where the demo differs.
2. `docs/rules-catalog.md`: insurance rules, formulas, permission control.
3. `docs/user-journey.md`: how each person uses the system.
4. `docs/project-plan.md`: goals, scope, agreed conventions and the state of each phase.
5. `docs/rnd/README.md`: technical decisions and what was built. `docs/rnd/coverage_survey.ipynb` shows which cases cover each rule.
6. `data/csv/`: 11 tables. `data/schema.sql`: PostgreSQL DDL of the data set. `data/clauses/`: the policy clauses as markdown. The app reads the same text from `data/csv/policy_clauses.csv`, so a change to a clause is made in both.

## Commands

The data-generation scripts were deleted (2026-12-15), so `data/csv/` is the source of truth and can no longer be regenerated. If you edit the data by hand, rerun `docs/rnd/coverage_survey.ipynb` (section 11 checks the ground truth still matches, section 12 checks the golden set is intact) to re-verify against `docs/rnd/rules_engine.py`.

`rules_engine.py` and the coverage-survey notebook use only the Python 3 standard library. The data is synthetic: names, phone numbers and national ID numbers are all fake. Currency is VND. Everything in the project, including the data, is in English.

## Experiment notebooks (`docs/rnd/agent_experiment.ipynb`, `docs/rnd/rag_experiment.ipynb`)

Only these two notebooks need extra libraries and call a paid API. By default they **do not call the API** until you set `CONFIRM_SPEND = True`.

```bash
uv pip install --python .venv/bin/python -r requirements.txt   # .venv already exists at the project root
read -s "ANTHROPIC_API_KEY?Paste the key then Enter: " && export ANTHROPIC_API_KEY   # zsh
code .   # fully quit VS Code first, then reopen it from this same terminal so it picks up the key
```

In VS Code: open the notebook, pick the `.venv` kernel, set `CONFIRM_SPEND = True` in the first cell and run from the top. The first run covers only 2 claims (`agent_experiment`: 4 runs; `rag_experiment` round 2: 6 runs, Haiku only, only the claims that failed in round 1). `rag_experiment` also has a free offline measurement part that runs without a key.

The folder `docs/rnd/infra/` has infrastructure experiments (Supabase, Gemini, Langfuse, Mem0, NeMo Guardrails, OpenRouter embeddings). They need their own Python 3.12 and the Supabase, Gemini, Langfuse and OpenRouter keys; see `docs/rnd/infra/README.md`.

The notebook `docs/rnd/vector_experiment.ipynb` (D11, clause lookup by vector) uses a Gemini key, not an Anthropic key: set `read -s "GEMINI_API_KEY?Paste the key then Enter: " && export GEMINI_API_KEY`. Gemini's free tier may use submitted content to improve Google products (the demo data is all fake). Without a key the cells that call Gemini skip themselves. Vectors are cached in `docs/rnd/vector_cache.json` (hashes and vectors only); a rerun reads this file, delete it to embed from scratch.

## Layout

```
docs/       business documents (Discovery): requirements, rules, journey, plan
docs/rnd/   R&D: README.md (main file), coverage-survey notebook and experiment notebooks
data/csv/   11 data tables (claims, policies, ...)
data/eval/  ground truth for daily tuning of the agent
data/golden/ ground truth for the final exam, must NOT be viewed or tuned against (golden.sha256 locks it)
data/clauses/  policy clauses as markdown (same text as data/csv/policy_clauses.csv)
backend/  Python 3.12 backend (see backend/README.md)
frontend/ Next.js web app (see frontend/README.md)
infra/terraform/  the AWS side of the deployment (see infra/terraform/README.md)
.github/workflows/  tests on main and pull requests; deploys main when started by hand (see infra/terraform/README.md)
data/guardrail_keywords.json, data/experiment_samples.json  guardrail keywords and sample texts, kept out of the code
docs/rnd/rules_engine.py  runnable rule specification (the ground truth); the notebooks import this file
```

Ground truth for the 93 scenario claims (`CL-1001` to `CL-1093`) is split in two places: `data/eval/` (62 claims, 20 gate cases) and `data/golden/` (31 claims, 11 gate cases). Golden rule: do not read it, do not tune the agent against it during implementation, run it only at the end of each phase. Check the golden set is intact: `cd data/golden && shasum -a 256 -c golden.sha256`. `claims` also holds 27 historical claims (`CL-001` to `CL-034`) that are already processed, used for the yearly limit, claim frequency, memory and RAG over past claims.
