# Frontend

A small Next.js page to try the claims agent by hand. It talks to the backend API (see `../backend/README.md`) and is styled with Tailwind CSS (set up as in the Next.js docs: `@tailwindcss/turbopack` in `next.config.ts`).

## Run it

1. Start the backend on port 8000 with `CLAIMS_SIGN_IN=header` (needs your own `GEMINI_API_KEY` in the shell for real agent runs).
2. `cd frontend && npm install && npm run dev`.
3. Open http://localhost:3000.

A staff sign-in opens the workspace; a customer sign-in opens a read-only list of that customer's claims with status and amount paid.

`NEXT_PUBLIC_API_URL` changes the API address (default `http://localhost:8000`).

## Deploying to Vercel

Import the GitHub repository in Vercel, set the root directory to `frontend`, and add `NEXT_PUBLIC_API_URL` (the https address of the backend, see `../infra/terraform/README.md`), `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`. The backend accepts browser calls only from the address given to it as `web_origin`, so preview addresses cannot call it.

## Sign-in

Set `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (see `.env.example`) and start the backend with `CLAIMS_SIGN_IN=supabase` and `SUPABASE_URL`. The page then asks for email and password and sends the access token with every call. There is no sign-up: an administrator creates the accounts. With both variables empty, the page shows the development account picker. The values are read when the app is built, so change them before `npm run build` (or in the Vercel project settings before deploying).

## What the page does

1. Sign in, or in development pick an account (sent as the `X-Account-Id` header).
2. See the claims that account may view and press "Run agent" on one. Each step shows while the agent works.
3. Read the agent's answer, each tool call (blocked calls are marked; input and output open as a foldable JSON tree) and the proposal it produced.
4. If you are the assigned approver, approve, modify the amount, or reject with a reason. API errors are shown with their `code`.
5. Click a claim id to read its history and the policy clauses behind it: for each run, what was cited and what a search retrieved (query, match score, wording). A proposal lists the clauses it cites.
6. Open "Dashboard" for the approval queue, claims by status, how claims were decided, what the gate blocked and the AI use per day, over the claims the account may see.
7. Press "Assistant" to ask about the queue, summarize the open claim or filter claims; a filtered list shows on the dashboard. It only reads, and it answers each question on its own.

## Layout

- `app/page.tsx`: chooses between sign-in and the development picker (`components/SignedInApp.tsx`, `components/PickerApp.tsx`).
- `components/Workspace.tsx`: the page of one account and its state; it is rebuilt when the account changes.
- `components/`: one component per panel (sign-in form, account picker, claim list, live run, run result, proposals, clause evidence, history, dashboard, assistant, the assistant's claim list).
- `lib/api.ts`: every API call and the `ApiError` type; `lib/runStream.ts`: reads the live event stream of a run; `lib/supabase.ts`: the sign-in client; `lib/useSignedInUser.ts`: follows the session; `lib/types.ts`: response shapes; `lib/format.ts`: amount formatting.

Checks: `npm run lint`, `npx tsc --noEmit`, `npm run build`.
