"use client";

import { useState } from "react";

/**
 * Turning down a claim under fraud check. There is no proposal, so nothing can be approved or paid from here.
 * Give it `key={claim id}`, so what was typed for one claim never reaches another.
 * @param onReject - reject with a reason.
 */
export function FraudRejectForm({ onReject }: { onReject: (reason: string) => void }) {
  const [reason, setReason] = useState("");
  return (
    <section className="item border-orange-400 dark:border-orange-400">
      <h3 className="text-sm font-semibold">Under fraud check</h3>
      <p className="my-1.5 text-sm">Nothing can be paid. Reject the claim with a reason, or leave it open.</p>
      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          onReject(reason);
        }}
      >
        <input className="field flex-1" placeholder="reason for rejecting" value={reason} onChange={(event) => setReason(event.target.value)} />
        <button className="btn btn-danger" type="submit" disabled={!reason.trim()}>
          Reject
        </button>
      </form>
    </section>
  );
}
