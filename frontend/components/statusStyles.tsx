import type { ClaimStatus } from "@/lib/types";

/** The states in the order work flows. */
export const STATUS_ORDER: ClaimStatus[] = [
  "submitted",
  "waiting_approval",
  "fraud_review",
  "approved_unpaid",
  "paid",
  "rejected",
  "withdrawn",
];

/** One strong fill per state, each with a text colour that stays readable on it; the same in light and dark. */
export const STATUS_FILLS: Record<ClaimStatus, string> = {
  submitted: "bg-blue-600 text-white",
  waiting_approval: "bg-orange-400 text-zinc-950",
  fraud_review: "bg-rose-600 text-white",
  approved_unpaid: "bg-amber-300 text-zinc-950",
  paid: "bg-emerald-400 text-zinc-950",
  rejected: "bg-slate-600 text-white",
  withdrawn: "bg-zinc-300 text-zinc-950",
};

/** What the money on a claim means in each state; states without an entry show none. */
export const AMOUNT_HEADINGS: Partial<Record<ClaimStatus, string>> = {
  waiting_approval: "Proposed",
  fraud_review: "Proposed",
  approved_unpaid: "Approved",
  paid: "Paid",
};

/** What each state means, in the words shown when a person asks. */
export const STATUS_HELP: Record<ClaimStatus, string> = {
  submitted: "Not decided yet. Run the agent on it to get a proposal, an automatic approval or a question about what is missing.",
  waiting_approval: "The agent sent a proposal. A person with a high enough role has to approve it, change the amount or reject it.",
  fraud_review: "Flagged as possible fraud, by two or more warning signals or in the sample data. Nothing can be paid while the flag is there; a manager can reject it.",
  approved_unpaid: "A person approved it, but the money has not gone out: the payment was stopped or has not run yet.",
  paid: "The money was paid. The claim is closed.",
  rejected: "Turned down. The claim is closed and nothing is paid.",
  withdrawn: "The customer took the claim back. The claim is closed.",
};

/** Line drawings on a 24 by 24 grid, so a state is told apart by more than its colour. */
const ICON_PATHS: Record<ClaimStatus, string> = {
  submitted: "M4 13l3-8h10l3 8v6H4zm0 0h5l1 3h4l1-3h5", // inbox
  waiting_approval: "M4 20h16M6 16l1-4 9-9 3 3-9 9z", // pen
  fraud_review: "M6 21V4m0 1h12l-3 4 3 4H6", // flag
  approved_unpaid: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zm0 4v5l3 2", // clock
  paid: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zm-4 9l3 3 5-6", // check
  rejected: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9 9l6 6m0-6l-6 6", // cross
  withdrawn: "M9 6l-4 4 4 4m-4-4h9a5 5 0 0 1 0 10h-3", // arrow back
};

/** The drawing of one state, in the colour of the text around it. */
export function StatusIcon({ status }: { status: ClaimStatus }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-5 shrink-0" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d={ICON_PATHS[status]} />
    </svg>
  );
}
