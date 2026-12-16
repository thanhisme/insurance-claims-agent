# Frontend

A small Next.js page to try the claims agent by hand. It talks to the backend API (see `../backend/README.md`) and is styled with Tailwind CSS (set up as in the Next.js docs: `@tailwindcss/turbopack` in `next.config.ts`).

## Run it

1. Start the backend on port 8000 (needs your own `GEMINI_API_KEY` in the shell for real agent runs).
2. `cd frontend && npm install && npm run dev`.
3. Open http://localhost:3000.

`NEXT_PUBLIC_API_URL` changes the API address (default `http://localhost:8000`).

## What the page does

1. Pick an account (a development stand-in for signing in; it is sent as the `X-Account-Id` header).
2. See the claims that account may view and press "Run agent" on one. Each step shows while the agent works.
3. Read the agent's answer, each tool call (blocked calls are marked) and the proposal it produced.
4. If you are the assigned approver, approve, modify the amount, or reject with a reason. API errors are shown with their `code`.
5. Click a claim id to read its history.
6. Open "Dashboard" for the approval queue, claims by status, how claims were decided, what the gate blocked and the AI use per day, over the claims the account may see.
7. Press "Assistant" to ask about the queue, summarize the open claim or filter claims; a filtered list shows on the dashboard. It only reads, and it answers each question on its own.

## Layout

- `app/page.tsx`: the page and its state.
- `components/`: one component per panel (account picker, claim list, live run, run result, proposals, history, dashboard, assistant, the assistant's claim list).
- `lib/api.ts`: every API call and the `ApiError` type; `lib/runStream.ts`: reads the live event stream of a run; `lib/types.ts`: response shapes; `lib/format.ts`: amount formatting.

Checks: `npm run lint`, `npx tsc --noEmit`, `npm run build`.
