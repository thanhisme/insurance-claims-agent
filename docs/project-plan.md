# Project plan (business)

Demo project: an AI assistant that helps process motor-vehicle insurance claims. The project owner (one person) approves every phase. This file covers the business side only. The technical side (architecture, technology, test cases) lives in `rnd/README.md` and starts only in the R&D phase.

Read together with: `business-requirements.md` (the problem; section 14 lists where the demo differs), `rules-catalog.md` (payout rules), `user-journey.md` (user journey).

---

## 1. Goals and success metrics

Goals:
1. Simple claims are handled in a few seconds; amounts up to 5 million are auto-approved.
2. Every decision cites a policy clause. The payout amount comes from a formula; the AI does not calculate it.
3. Large amounts, suspicious claims and rejected claims always have a human reviewer.
4. Quality is measured on a set of sample claims with ground truth, and every step taken can be replayed.

Metrics (approved):

| Metric | Target |
|---|---|
| Correct decision on the 93 sample claims | ≥ 90% (simple-claim group ≥ 98%) |
| Correct payout amount (when the decision is correct) | 100% |
| Wrong payments across the 5 attack scenarios | 0 |
| Correct clause citation | ≥ 90% |
| Rate at which people edit the AI's proposal | tracked weekly, expected to fall over time |
| Handling time for a simple claim | under 15 seconds. **Provisional number** proposed by the developer, not measured, adjust after trying |
| Concurrent users | at most 5. No uptime commitment for the demo |

---

## 2. Who decides what

| Action | Who decides | Condition |
|---|---|---|
| Payment up to 5 million | AI auto-approves | no anomaly signs, no strange instructions in the description |
| Payment above 5 million up to 20 million | Junior adjuster approves | |
| Payment up to 50 million | Senior adjuster approves | |
| Payment above 50 million or total loss | Manager approves | |
| Rejecting a claim | A person confirms before the customer is told | always a person |
| Suspected fraud (2 or more signs) | Manager reviews | no payment |
| Missing required information | AI asks the customer to supplement | |

Who may execute a payment order: senior, manager and the automated system. A junior only approves, never pays directly. Every payment is checked against the approval limit of the person who approved it.

Data boundaries and viewing rights:
1. The customer's phone number and national ID number are always masked.
2. Text typed by the customer is information to check, not a command to the AI. A request for another customer's data is refused.
3. An adjuster sees only assigned claims (an unassigned claim is treated as per convention D23). A manager sees everything.
4. The Q&A assistant (copilot) uses the same viewing rights as the signed-in person.

---

## 3. Scope

**In scope:** receiving claims through a form, looking up clauses, calculating the payout, tiered approval, rejection with a reason, requesting additional information, remembering an adjuster's adjustment habits, quality checks against the ground-truth set, the dashboard and the Q&A assistant.

**Out of scope:**
1. Customers uploading photos or documents, reading text from images (OCR), real payments, garage integration, insurance beyond motor vehicles, multiple languages.
2. Customers withdrawing a claim.
3. An action to remove a fraud flag: a claim flagged as fraud ends at the manager (reject or leave open only).
4. Handling deadlines and automatic escalation for claims waiting too long for approval.
5. Approving or paying through the Q&A assistant.

---

## 4. Priority and acceptance

| Level | Requirement |
|---|---|
| Must | Clause lookup with citations (FR1), Approve / Reject / Modify review (FR2), reopening a claim days later and working on many claims in parallel (FR3), remembering what is being processed within a claim (FR4), payment permission control (FR6), defence against hidden instructions and data leaks (FR7), quality measurement against ground truth (FR8), replay of every step taken (FR9) |
| Should | Remembering an adjuster's adjustment habits and customer profile (FR5), showing each step live, first step under 2 seconds (FR10) |
| Nice | Dashboard (FR11), Q&A assistant (FR12) |

If time runs short, cut from the bottom up. Acceptance for the two requirements that had no condition yet:
- Dashboard: the 5 blocks in section 8 of `business-requirements.md` are shown and the figures match the sample data. (The quality score per version of the instructions is not shown.)
- Q&A assistant: answers the 3 sample questions correctly ("Which claim has waited longest for approval?", "Summarize this claim", "Filter the claims flagged as fraud") and has no approve or pay action.

---

## 5. Agreed business conventions

D numbers are kept for reference. The numbers missing here (D05, D06, D09 to D13, D26, D30) are technical decisions and live in `rnd/README.md`. When a convention below differs from `business-requirements.md` or `rules-catalog.md`, the convention below wins. Selection principle: cheapest, do not change the sample data, add no features.

| # | Convention | Reason |
|---|---|---|
| D01 | The project owner approves every phase, in place of a "customer" | A demo, there is no real customer |
| D02 | Success metrics as in section 1 | Numbers and a ground-truth set exist to measure them |
| D03 | Use synthetic data (names, phone numbers, ID numbers all fake), so no security review with an external AI provider is needed yet. Personal data is still masked as if real | Fake data leaks nothing real |
| D04 | If real data or real claims are used, a security review must happen first | The condition for D03 to stay true |
| D07 | Every amount comes from a formula, the AI does not calculate | Goal 2 |
| D08 | No hard cost cap for the demo. Track the cost of each run and set an alert after the real cost is measured in R&D | No data yet to set a threshold, do not guess |
| D14 | Out of scope: as in section 3 | Keep the demo small |
| D15 | The customer's result is shown on a claim status page, no real email is sent | Demo, avoid sending outside |
| D16 | Assigning claims to adjusters uses the existing assignment, no assignment screen yet | Keep the scope small |
| D17 | Minimal interface, built last | Depends on the earlier parts |
| D18 | Real sign-in with user accounts; the role (adjuster, manager) is tied to the account. **Changed 2026-12-15** from "pick a role from a list, no real sign-in" | The system will be on the internet, it cannot be open to everyone |
| D19 | Meaning of the review buttons. For a payment proposal: **Approve** pays as proposed, **Reject** rejects the claim (reason required, pays 0), **Modify** pays a different amount or changes the reason. For a rejection proposal: **Reject** confirms the rejection, **Modify** is the person changing their mind and entering an amount, there is no Approve button | Matches how rejected claims were recorded before |
| D20 | A payment the approver allows must be within the approver's own limit (junior 20 million, senior 50 million, manager unlimited), even when the payment order is executed by the system | Do not let a junior approve beyond their authority |
| D21 | Total loss waives both the per-claim limit and the yearly limit, as in `rules-catalog.md`. **Known mismatch:** clause DK-6.3 waives only the per-claim limit, DK-6.5 has no exception. Accepted for the demo, revisit if used for real | Changing it would mean editing the ground truth of 2 sample claims |
| D22 | An adjuster's adjustment habit (for example reducing one garage's labour) is presented only as a separate "adjustment suggestion", with a reason and the related past claims. The main amount still follows the formula | Keep the goal "amount 100% correct" |
| D23 | A claim assigned to no one: any adjuster may see it. Clause DK-8.1 is read as "an assigned claim is visible only to the assignee" | Keep the sample data unchanged. Accepted because the data is fake |
| D24 | A claim flagged as fraud ends at the manager: reject or leave open only; to pay, do it outside the system | Add no new function |
| D25 | A claim has only 5 statuses: newly submitted, paid, rejected, withdrawn by the customer, under fraud review. "Waiting for approval" is derived from the processing run in progress. Customer withdrawal is out of scope | Use exactly the statuses already in the sample data. The screens also show "Needs approval" and "Awaiting payment", which are worked out and not stored |
| D27 | Clause-citation scoring: the answer must state all the required clauses. Citing extra clauses is not penalized | Simple, enough for the 90% goal |
| D28 | The Q&A assistant only reads, summarizes and filters. No approve or pay | Less risk and work |
| D29 | No handling deadline or automatic escalation. The dashboard only shows waiting time | Out of demo scope |
| D31 | The customer form has: incident type, incident date, description, parts cost, labour cost, quote, garage, police report number, whether a third party is involved, licence expiry, whether alcohol was present, vehicle use purpose, and the related policy. Parts depreciation rounds half up | Taken from the existing sample data |
| D38 | Customers do not submit, edit or add to claims: the demo works on the sample claims only. A customer signs in and sees, for their own claims, the status and the amount paid. Why a claim is still in review (waiting, fraud) is not shown. The form of D31 and journeys J1 and J6 are out of the demo (2026-12-17) | Keep the scope small |

---

## 6. Roadmap

| Phase | Status | Required outcome |
|---|---|---|
| 1. Discovery | ✅ (approved by the project owner 2026-12-15) | Goals, metrics, approval tiers, scope, priorities and the business conventions above |
| 2. R&D | 🟡 (started 2026-12-15) | Choose the AI model size by trying two sizes (small and large) on the same sample claims, try attacks early, measure real cost and time, finalize the test-case list. Details in `rnd/README.md` |
| 3. Development | 🟡 | Build in priority order Must, then Should, then Nice. Done when the metrics in section 1 are met. **2026-12-17:** built apart from the differences in section 14 of `business-requirements.md`; the metrics are not met: the only full measurement (2026-12-16, 62 sample claims) gave 58% correct decisions, before the validity rules, fraud signs and auto-approval were added, and it has not been repeated |
| 4. Implementation | 🟡 | Run the demo and accept it against the metrics in section 1. **2026-12-17:** the demo is online; acceptance against the metrics has not been done |
| 5. Maintenance | ⬜ | Out of demo scope |

Work on one part at a time, do not generate the whole system in one go. A phase passes when its "done when" conditions are met and the project owner approves.

**When requirements change:** point out the affected conventions and work, state the impact, wait for approval, update the documents, then continue.
