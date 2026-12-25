# Frontend

The web app of the claims agent. It talks to the backend API (see `../backend/README.md`) and is styled with Tailwind CSS (set up as in the Next.js docs: `@tailwindcss/turbopack` in `next.config.ts`).

## Run it

1. Start the backend on port 8000. For the account picker (no sign-in) use `CLAIMS_SIGN_IN=header`; real agent runs need a model and its key, see `../backend/README.md`.
2. `cd frontend && npm install && npm run dev`.
3. Open http://localhost:3000.

Settings are in `.env.example`; copy it to `.env.local`. They are read when the app is built and end up in the browser, so none of them may be a secret key.

| Variable | What it does |
|---|---|
| `NEXT_PUBLIC_API_URL` | Address of the API, default `http://localhost:8000` |
| `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Set both to require sign-in (the backend then needs `CLAIMS_SIGN_IN=supabase` and `SUPABASE_URL`); leave both empty for the account picker |
| `NEXT_PUBLIC_DEMO_ACCOUNT_PASSWORD` | Optional. The password of the demo account (`demo@claims.example.com`). The guide page shows it to **everyone who can open the site**, who can then sign in, approve claims and use up the model quota. The other sample accounts' passwords are never shown |

## What a person sees

- **Sign-in:** email and password. There is no sign-up: an administrator creates the accounts.
- **Work queue:** a coloured card per status, each with a count and an explanation, over the table of claims in that status. An open claim has four tabs: Claim (what was submitted, and the Approve / Modify / Reject form when a proposal waits for this person, or for a manager the Reject form on a claim under fraud check), Agent run (each step with its tool input and output, tokens, cost and time, kept after a reload), Clauses and History. Clauses lists what each run cited and what its searches found; a cited clause reads "added by system rules" when the system added it, and "not from a search" when the agent cited it without finding it in that run. "Run agent" is offered only where a run can change something.
- **Reports:** the status cards, the decision figures, the approval queue and the AI use per day.
- **Assistant** (chat-bubble button): asks about the queue, summarizes the open claim or filters claims; a filtered list shows on Reports. It only reads, and it answers each question on its own.
- **Guide** (`/guide`, no sign-in needed): what the app is, a short tour, the sample accounts, the statuses and who can approve what.
- **Account menu:** light, dark or system theme, and sign out.
- A customer's sign-in opens a read-only list of their own claims with status and amount paid.

## Layout

- `app/page.tsx` chooses between sign-in (`components/SignedInApp.tsx`) and the development picker (`components/PickerApp.tsx`); `app/guide/page.tsx` is the user guide; `app/layout.tsx` sets the theme before the first paint.
- `components/Workspace.tsx`: the staff screens of one account and their state; it is rebuilt when the account changes.
- `components/`, work queue and claim: `StatusCards`, `statusStyles`, `ClaimTable`, `ClaimDetail`, `ClaimInfo`, `DecisionForm`, `FraudRejectForm`, `LiveRunPanel`, `RunResultPanel`, `JsonBlock`, `EvidencePanel`, `EventLog`.
- `components/`, reports and assistant: `DashboardPanel`, `ShownClaimsCard`, `CopilotPanel`, `ChatMessages`, `ChatComposer`, `AssistantButton`, `AssistantGuide`, `AssistantIcon`.
- `components/`, around them: `MainTabs`, `UserMenu`, `ThemeToggle`, `GuideLink`, `HoverTip`, `InlineScript`, `SignInForm`, `AccountPicker`, `CustomerPage`.
- `lib/`: `api.ts` every API call and the `ApiError` type; `runStream.ts` the live events of a run; `supabase.ts` and `useSignedInUser.ts` the session; `types.ts` response shapes; `format.ts` labels and amounts; `views.ts` the two screens; `theme.ts` and `themeScript.ts` the colour theme; `errors.ts`, `placeUnder.ts`.

The guide page repeats the sample accounts, the approval limits and the auto-approve limit as text: change it when `data/csv/adjusters.csv` or `backend/src/claims_agent/gate/limits.py` change.

Checks: `npm run lint`, `npx tsc --noEmit`, `npm test` (Vitest; the unit tests sit next to the code as `lib/*.test.ts`), `npm run build`.

## Matching the API

`lib/types.ts` is written by hand. `lib/contract.ts` checks it against the API: `lib/openapi.json` is the API's own description, `lib/api-schema.d.ts` is made from it, and `npx tsc --noEmit` fails when a type in `types.ts` asks for a field the API no longer sends or sends with another type. After changing a route or a schema in the backend, update both files: `cd backend && uv run python -m claims_agent.api.openapi_snapshot ../frontend/lib/openapi.json`, then `cd frontend && npm run schema`. A backend test and the CI fail when `openapi.json` is out of date. The events of the run stream (`RunEvent`) and the bodies the web app sends are not in this check.

## Browser tests

`npx playwright test` drives the app in Chromium (Playwright, config in `playwright.config.ts`, tests in `e2e/`). It starts both servers itself: the API from `e2e/server/e2e_app.py` (the sample claims, everything in memory, a fake model, so no key and no cost; needs `uv sync` in `../backend`) on port 8100 and the built web app in picker mode on port 3100. Each run starts from an empty state. The first time, install the browser with `npx playwright install chromium`. Tests cover running the agent, approving, changing an amount, rejecting, rejecting a claim under fraud check, what another adjuster cannot see, the history of a paid claim, a payment that fails and is retried, the guide page and the assistant (`e2e/copilot.spec.ts`: the longest-waiting claim, a typed question, the open claim, a filter that puts a list on the page, a colleague's claim refused, a failed question, closing and switching account). For the assistant the fake model picks the tool from the question and words the answer from what the real tool returned (`e2e/server/copilot_script.py`), so the tools, the access checks and the page are tested, not the model. A customer's sign-in is not covered: it needs Supabase. In CI the job `e2e` of `.github/workflows/tests.yml` runs them and keeps the report and, for a failure, a screenshot and a trace as an artifact.

## Deploying to Vercel

1. In the Vercel project set `NEXT_PUBLIC_API_URL` (the https address of the API, see `../infra/terraform/README.md`), `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`.
2. If the API changed, deploy it first: the page may rely on what the new version returns.
3. The deploy workflow, started by hand, publishes the page after the API, once GitHub is set up (see "Deploy from GitHub" in `../infra/terraform/README.md`). By hand: `npx vercel deploy --prod` from a copy of this folder that is linked to the project.

The API accepts browser calls only from the address given to it as `web_origin`, so preview addresses cannot call it.
