import type { ClaimStatus, Decision } from "./types";

/** Format an amount in VND with thousands separators, for example 16000000 -> "16,000,000 VND". */
export function formatVnd(amount: number): string {
  return `${new Intl.NumberFormat("en-US").format(amount)} VND`;
}

/**
 * Say in one line what a person's decision led to.
 * @param decision - the answer of the approve or reject call.
 * @returns text such as "CL-1002 approved, 16,000,000 VND paid" or "CL-1002 rejected".
 */
export function describeDecision(decision: Decision): string {
  if (decision.outcome === "rejected") return `${decision.claim_id} rejected`;
  const payment = decision.payment;
  if (payment?.status === "paid") return `${decision.claim_id} approved, ${formatVnd(payment.amount)} paid`;
  if (payment?.status === "already_paid") return `${decision.claim_id} approved, it had already been paid`;
  return `${decision.claim_id} approved but NOT paid: ${payment?.message ?? "no payment was attempted"}`;
}

/** Format a share between 0 and 1 as a whole percentage; "–" when there is nothing to take a share of. */
export function formatPercent(share: number | null): string {
  return share === null ? "–" : `${Math.round(share * 100)}%`;
}

/** Format a waiting time in the largest unit that fits, for example 90 -> "1 min" and 200000 -> "2 days". */
export function formatDuration(seconds: number): string {
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h`;
  const days = Math.floor(seconds / 86400);
  return days === 1 ? "1 day" : `${days} days`;
}

/** How each claim status is written on screen. */
export const STATUS_LABELS: Record<ClaimStatus, string> = {
  submitted: "Submitted",
  waiting_approval: "Waiting for approval",
  approved_unpaid: "Approved, not paid",
  paid: "Paid",
  rejected: "Rejected",
  fraud_review: "Fraud review",
  withdrawn: "Withdrawn",
};

/** Show a model cost in US dollars; runs cost fractions of a cent, so four decimals. A dash when the price is unknown. */
export function formatUsd(amount: number | null): string {
  return amount === null ? "–" : `USD ${amount.toFixed(4)}`;
}
