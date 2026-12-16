import { formatVnd } from "@/lib/format";
import type { RunResult } from "@/lib/types";

/** What the last agent run did: the answer, each tool call, and the proposal it produced. */
export function RunResultPanel({ claimId, result }: { claimId: string; result: RunResult }) {
  return (
    <section>
      <h2>Agent run on {claimId}</h2>
      <p>{result.answer}</p>
      <ol className="list">
        {result.tool_calls.map((call, index) => (
          <li key={index}>
            <code>{call.name}</code>
            <details>
              <summary>{call.output.startsWith("BLOCKED") ? "blocked by the gate" : "result"}</summary>
              <pre>{call.output}</pre>
            </details>
          </li>
        ))}
      </ol>
      {result.proposal ? (
        <p>
          Proposal: <strong>{result.proposal.decision}</strong>, {formatVnd(result.proposal.payout)}, approver{" "}
          {result.proposal.approver_role}
        </p>
      ) : (
        <p className="muted">No proposal is waiting on this claim.</p>
      )}
    </section>
  );
}
