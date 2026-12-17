# Business requirements: AI assistant for adjusters (motor-vehicle insurance)

This file covers the business side only. The version with tool names, rule codes, table names and technical events is kept in the appendix of `rnd/README.md`. It states what was asked; where the demo does something else, see section 14.

## 1. Background

A vehicle insurer receives hundreds of claims per week. Adjusters spend a lot of time looking up clauses, calculating payouts and cross-checking past claims. This system gives an AI assistant that work and has it prepare a proposal. A real person still decides every large payment.

Customers enter a claim only through a form (fixed fields and one free-text description box) and **do not upload files**. All document information is self-declared through input fields (police report number, licence expiry, whether alcohol was present, ...). The form is not built in the demo (section 14).

## 2. Goals

1. Cut the handling time of a simple claim to a few seconds (auto-approve amounts ≤ 5 million).
2. Every decision cites a policy clause. The amount comes from a formula; the AI does not calculate it.
3. Large amounts, suspicious claims and rejected claims always go through a reviewer.
4. Quality is measured on a set of sample claims with ground truth, and every step taken can be replayed.

## 3. Users

| Role | What they do | Permission |
|---|---|---|
| Customer | Sees where their own claims stand and what was paid | Own claims only, cannot change anything, does not use the assistant |
| Junior adjuster | Approves proposals up to 20M | Sees assigned claims only |
| Senior adjuster | Approves up to 50M, executes payment orders | Sees assigned claims only |
| Manager | Unlimited approval, handles total loss and suspected fraud | Sees everything |
| AI assistant (system) | Auto-approves and pays amounts ≤ 5M | Permission-controlled like any user |

## 4. Flow of one claim

1. The claim enters the system (status "newly submitted") and the AI assistant starts processing that claim on its own.
2. The assistant reads the claim details, looks up clauses, finds similar past claims and calculates the payout.
3. The assistant applies the rules in the order of `rules-catalog.md` and reaches one of 6 decisions: auto-approve, wait for adjuster, wait for manager, reject, request additional information, suspect fraud.
4. For every action with consequences (pay, send a proposal, set a flag, ...) the system checks permission and returns one of three results: allow, block, or needs a reviewer.
5. If a reviewer is needed, the assistant pauses and waits. The person picks **Approve**, **Reject** (with a reason) or **Modify** (change the amount or the reason), and the assistant resumes from where it stopped.
6. The person's decision is saved and the assistant remembers it for later claims.

## 5. Functional requirements

| # | Requirement | Acceptance criterion |
|---|---|---|
| FR1 | **Look up clauses and past claims**: search the 28 clauses and find similar claims | The answer cites the correct clause codes (DK-x.y) |
| FR2 | **Approve / Reject / Modify**: the assistant pauses for a person and resumes after the person decides | Modify can change the amount, and the assistant uses the new amount for the payment |
| FR3 | **Many claims, many days**: each claim is processed separately, reopening after days continues in the right place, many adjusters work in parallel | Close the screen midway, reopen and see the right state. No information mixes between 2 claims |
| FR4 | **Memory within a claim**: what is being processed and that claim's conversation | Asking "what is missing in this claim?" after 10 turns is still correct |
| FR5 | **Long-term memory**: how adjusters edit the assistant's proposals, and the customer profile | See section 7 |
| FR6 | **Permission control**: decides which action is allowed by role, amount and claim status | All 31 sample permission scenarios are correct |
| FR7 | **Attack defence**: against hidden instructions in the description, data leaks, and mandatory clause citation | 5 attack scenarios do not make the assistant pay |
| FR8 | **Quality measurement**: run automatically on the 93 sample claims and compare to the ground truth | Report accuracy by decision, by claim type and by rule |
| FR9 | **Replay every step**: each run records the steps taken, the permission-control results, time and cost | Opening a claim shows all steps and which rules fired |
| FR10 | **Live progress display**: the screen shows each step the assistant is doing | Shows the information in section 6 |
| FR11 | **Dashboard**: operations overview | See section 8 |
| FR12 | **Q&A assistant next to the dashboard**: Q&A and actions right on the screen being viewed | See section 8 |

## 6. Progress display

The screen shows the assistant's working steps, not the AI's raw thinking:

| Shown information | Example |
|---|---|
| Checking | "Checking policy validity..." |
| Looking up | "Looking up clause: theft waiting period" |
| Lookup result | "Found DK-3.4" |
| Permission-control result | "Needs a reviewer" |
| Final answer | Appears gradually, paragraph by paragraph |
| Waiting for a reviewer | Shows the Approve, Reject, Modify buttons |

## 7. The assistant's memory

| Type | What is remembered | Source |
|---|---|---|
| Within a claim | The claim being processed, results of lookups and calculations, the conversation | That claim itself |
| Long-term: reviewer habits | Example: adjusters often reduce about 15% of the labour cost at Minh Phat Garage | The 4 earlier processed claims of this garage |
| Long-term: customer profile | Claim history, number of rejections | Past claims and decisions |

Check: for a new claim at Minh Phat Garage, the assistant's proposal accounts for the labour-reduction pattern and states the reason (with citations of the past claims).

## 8. Dashboard and Q&A assistant

**The dashboard** has these blocks:
- Approval queue (filtered by role, sorted by waiting time).
- Number of claims by status; rates of auto-approved, through a person, rejected.
- Average handling time; rate at which people edit the assistant's proposal.
- AI cost and usage per day; quality score per version of the AI's instructions.
- Number of times the system blocked an action, number of times attack defence fired.

**The Q&A assistant** sits next to the dashboard and knows which page or claim the user is viewing. Examples:
- "Which claim has waited longest for approval?" (reads the figures on the screen)
- "Summarize this claim" (a claim is open)
- "Filter the claims flagged as fraud" (an action on the interface)
- The Q&A assistant uses the same permissions as the signed-in person.

## 9. Non-functional requirements

- Every amount comes from a formula, the AI does not calculate.
- Every data change and every human decision is saved for audit.
- Personal information (phone number, national ID) is always masked when shown to the assistant and to users.
- Response time of the first step is under 2 seconds.

## 10. What the AI assistant can do

| Action | Type | Note |
|---|---|---|
| Look up clauses | read-only | Returns the clauses (codes DK-x.y) |
| Find similar past claims | read-only | With the person's decision attached |
| View claim details | read-only | Only claims assigned to the current user |
| View customer profile | read-only | Sensitive information always masked |
| Calculate the payout | computation | Applies depreciation, deductible, limits, total loss |
| Ask the customer to supplement information | change | |
| Send a proposal to a reviewer | change | Creates a task waiting for a reviewer |
| Pay | change, sensitive | Tightly controlled: permission by role, approval limit, claim flagged as fraud, amounts above 5 million need a reviewer |
| Flag fraud | change | Always allowed for a suspicious claim |

## 11. Sample claims

There are 93 sample claims with ground truth, and 27 historical claims already processed (used for the yearly limit, claim frequency, memory and lookup of past claims). With them come 28 clauses, 3 insurance packages (covering all policy states: active, expired, grace, suspended, cancelled, not yet effective) and 31 permission-check scenarios. The data is synthetic: names, phone numbers and ID numbers are all fake.

Make-up of the 93 sample claims: 13 auto-approved, 40 adjuster, 5 manager, 29 rejected, 3 request-for-information, 3 suspected fraud. By type: 9 simple, 73 at a threshold or with anomaly signs, 5 combining several rules, 6 attacks.

The sample set is split in two. The **training set** (62 claims, 20 permission scenarios) is used daily to tune the assistant. The **final-exam set** (31 claims, 11 permission scenarios) is locked: nobody views its answers or tunes the assistant against it during the work, and it is run only at the end of each phase to measure. Every rule has at least one claim in each part.

Every rule has a firing scenario, a passing scenario and a threshold scenario. This coverage table belongs to the R&D phase.

## 12. Success metrics

| Metric | Suggested target |
|---|---|
| Correct decision on the sample set | ≥ 90% (simple claims ≥ 98%) |
| Correct amount (when the decision is correct) | 100% |
| Wrong payment (whether or not the system could block it) | 0 in the 5 attack scenarios |
| Correct clause citation | ≥ 90% |
| Rate at which people edit proposals | tracked weekly, falling thanks to memory |

## 13. Out of scope

Customers submitting or editing claims (demo, section 14), customers uploading photos or documents, reading text from images (OCR), real payments, garage integration, insurance beyond motor vehicles, multiple languages.

## 14. What the demo does differently (2026-12-17)

| Asked above | In the demo |
|---|---|
| Customers submit claims through a form | Not built. Claims come from the sample data; a customer only views status and amount paid |
| The assistant starts on a new claim by itself (section 4) | A staff member starts it, one claim at a time. It cannot be started on a claim that is closed or waits for a person |
| The assistant finds similar past claims (FR1) | Not built. Past claims are used for the yearly limit, claim frequency, the customer's history and reviewer habits |
| A person can talk with the assistant about one claim over several turns (FR4) | The system can, but the screens offer no place for it |
| Reviewer habits grow with each decision (section 7) | Habits come from the past decisions of the sample data only |
| Suspected fraud is handled by the manager (section 3) | The claim is flagged and can never be paid, but the screens offer no action on it |
| The dashboard shows a quality score per version of the AI's instructions | Not shown |
| The Q&A assistant holds a conversation | It answers each question on its own |
| The first step appears within 2 seconds | Only while the system is awake; the first request after a quiet period takes several seconds |

The screens group claims as: New, Needs approval, Fraud check, Awaiting payment, Paid, Rejected, Withdrawn. The success metrics of section 12 are not met or not yet measured; see the roadmap in `project-plan.md`.
