# Insurance Claims Agent

A demo AI agent for motor-vehicle insurance claims. It reads a claim, checks it against the policy and the rules, and proposes what to do, while a person decides every large payment. All data is made up and no real money moves.

What it shows: RAG through tools, Approve / Reject / Modify review, saved conversations, long-term memory, a policy gate, guardrails, evaluation, tracing, live streaming of a run, a work queue, reports and a read-only assistant.

- App: https://insurance-claims-agent.vercel.app (sign-in needed)
- User guide, no sign-in needed: https://insurance-claims-agent.vercel.app/guide

## Tech stack

```
web page (Next.js, on Vercel)  ->  API (FastAPI + LangChain, one AWS Lambda)  ->  Supabase (sign-in, Postgres with pgvector)
                                                        |
                                                        +-> Gemini (model), OpenRouter (clause search)
```

| Part | Choice | Used for |
|---|---|---|
| Web page | Next.js 16, React 19, Tailwind CSS 4, TypeScript | Work queue, claim screens, reports, assistant, user guide |
| API | Python 3.12, FastAPI, Uvicorn, uv | Endpoints, live events of a run (server-sent events) |
| Agent | LangChain 1.7, LangGraph | The tool-calling loop, run limits, one saved conversation per claim |
| Model | Gemini `gemini-3.1-flash-lite`; Anthropic Claude is also supported | The agent's reasoning, chosen with environment variables |
| Clause search (RAG) | OpenRouter embeddings (`nvidia/nemotron-3.5-embed-1b:free`, 2048 dimensions), pgvector and Postgres full text | Finds the policy clauses to cite, ranked by meaning and by words |
| Database and sign-in | Supabase: Postgres 17 with pgvector, Auth | Proposals, decisions, payments, audit, conversations, clause vectors, accounts |
| Memory | Mem0 | Reviewer habits per garage |
| Guardrails | NeMo Guardrails (regex rails) and a keyword scan of customer text | Orders hidden in text, requests for other people's data, ID numbers |
| Tracing and evaluation | Langfuse (when its keys are set), the app's own run trace, an eval runner | Replay of each step, cost, accuracy by decision and rule |
| Hosting | AWS Lambda (arm64 container image, function URL, `ap-southeast-1`), Vercel | The API and the web page |
| Infrastructure | Terraform | The AWS side |
| CI/CD | GitHub Actions | Tests on every pull request and push to `main`; a deploy workflow started by hand, signing in to AWS with OpenID Connect |

## Folder structure

```
backend/            Python API, agent, tools, policy gate, guardrails, evaluation and tests (see backend/README.md)
frontend/           Next.js web page (see frontend/README.md)
infra/terraform/    the AWS side of the deployment (see infra/terraform/README.md)
data/
  csv/              11 sample tables (claims, policies, customers, clauses, rules, ...)
  clauses/          the policy clauses as markdown (the app reads the same text from csv/policy_clauses.csv)
  eval/             expected answers for daily tuning of the agent
  golden/           expected answers for the final check; must NOT be viewed or tuned against
  schema.sql        PostgreSQL DDL of the data set
  guardrail_keywords.json, experiment_samples.json   keyword lists and sample texts, kept out of the code
  cache/            files made while running (not in git)
docs/               business documents: requirements, rules, user journey, plan
docs/rnd/           technical decisions, rule specification (rules_engine.py), coverage survey and experiments
.github/workflows/  tests.yml (tests), checks.yml (library vulnerabilities, Terraform syntax) and deploy.yml (deploy, started by hand)
requirements.txt    libraries of the experiment notebooks in docs/rnd/
```

## Documents

Read them in this order:

1. [Business requirements](docs/business-requirements.md): the problem, the requirements and where the demo differs.
2. [Rules catalog](docs/rules-catalog.md): insurance rules, formulas and permission control.
3. [User journey](docs/user-journey.md): how each person uses the system.
4. [Project plan](docs/project-plan.md): goals, scope, agreed conventions and the state of each phase.
5. [R&D](docs/rnd/README.md): technical decisions and what was built. The notebook `docs/rnd/coverage_survey.ipynb` shows which cases cover each rule.

## Run and deploy

1. Run the tests (no network, no cost): `cd backend && uv sync --python 3.12 && uv run pytest`.
2. Backend on port 8000: see [backend/README.md](backend/README.md).
3. Web page on port 3000: see [frontend/README.md](frontend/README.md).
4. Deploy: the `deploy` workflow on GitHub (Actions, deploy, Run workflow) tests `main`, then puts the API and the web page online. Its setup and the steps from your own machine are in [infra/terraform/README.md](infra/terraform/README.md) and [frontend/README.md](frontend/README.md).

## Data

The data is synthetic: names, phone numbers and national ID numbers are all fake. Currency is VND. Everything in the project, including the data, is in English.

- `data/csv/` is the source of truth. After editing it by hand, rerun `docs/rnd/coverage_survey.ipynb`: section 11 checks that the expected answers still match `docs/rnd/rules_engine.py`, section 12 checks that the golden set is intact. The notebook and the rules engine use only the Python 3 standard library.
- The 93 scenario claims (`CL-1001` to `CL-1093`) have expected answers in two places: `data/eval/` (62 claims, 20 gate cases) and `data/golden/` (31 claims, 11 gate cases). `claims` also holds 27 historical claims (`CL-001` to `CL-034`) that are already processed; they feed the yearly limit, claim frequency, memory and lookup of past claims.
- Golden rule: do not read the golden set, do not tune the agent against it, run it only at the end of a phase. Check that it is intact: `cd data/golden && shasum -a 256 -c golden.sha256`.
