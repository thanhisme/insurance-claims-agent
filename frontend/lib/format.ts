import type { Decision } from "./types";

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
