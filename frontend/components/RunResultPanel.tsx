import { formatVnd } from "@/lib/format";
import type { RunResult } from "@/lib/types";

/** What the last agent run did: the answer, each tool call, and the proposal it produced. */
export function RunResultPanel({ claimId, result }: { claimId: string; result: RunResult }) {
  return (
    <section>
      <h2>Agent run on {claimId}</h2>
      <p className="answer">{result.answer}</p>
      <ol className="list">
        {result.tool_calls.map((call, index) => {
          const blocked = call.output.startsWith("BLOCKED");
          return (
            <li key={index}>
              <div className="item-head">
                <code>{call.name}</code>
                {blocked && <span className="badge blocked">blocked by the gate</span>}
              </div>
              <details>
                <summary>output</summary>
                <pre>{call.output}</pre>
              </details>
            </li>
          );
        })}
      </ol>
      {result.proposal ? (
        <p>
          Proposal: <span className="badge warn">{result.proposal.decision}</span>{" "}
          <span className="amount">{formatVnd(result.proposal.payout)}</span>
          <span className="muted"> · approver {result.proposal.approver_role}</span>
        </p>
      ) : (
        <p className="muted">No proposal is waiting on this claim.</p>
      )}
    </section>
  );
}
