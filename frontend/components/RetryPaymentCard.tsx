"use client";

/**
 * Shown on a claim a person approved whose payment did not go out, for example because the connection was lost.
 * The amount is the one that was approved; the gate still decides whether it is paid.
 * @param onRetry - ask the server to pay the approved amount.
 */
export function RetryPaymentCard({ onRetry }: { onRetry: () => void }) {
  return (
    <section className="item border-amber-400 dark:border-amber-400">
      <h3 className="text-sm font-semibold">Approved, not paid yet</h3>
      <p className="my-1.5 text-sm">A person approved this claim, but the payment did not go out. Try the payment again.</p>
      <button className="btn btn-primary" type="button" onClick={onRetry}>
        Retry payment
      </button>
    </section>
  );
}
