import { JsonBlock } from "@/components/JsonBlock";
import { formatVnd } from "@/lib/format";
import type { RunResult } from "@/lib/types";

/** What the last agent run did: the answer, each tool call, and the proposal it produced. */
export function RunResultPanel({ claimId, result }: { claimId: string; result: RunResult }) {
  return (
    <section className="card">
      <h2 className="card-title">Agent run on {claimId}</h2>
      <p className="mb-3 rounded border-l-4 border-blue-500 bg-zinc-50 px-3 py-2 dark:bg-zinc-950">{result.answer}</p>
      <ol className="mb-3 flex flex-col gap-2">
        {result.tool_calls.map((call, index) => (
          <li key={index} className="item">
            <div className="flex flex-wrap items-center gap-2">
              <code className="text-sm">{call.name}</code>
              {call.output.startsWith("BLOCKED") && <span className="badge badge-blocked">blocked by the gate</span>}
            </div>
            <details>
              <summary className="cursor-pointer text-xs text-zinc-500">input and output</summary>
              <p className="mt-2 text-xs font-semibold text-zinc-500">Input</p>
              <JsonBlock value={call.arguments} />
              <p className="mt-2 text-xs font-semibold text-zinc-500">Output</p>
              <JsonBlock value={call.output} />
            </details>
          </li>
        ))}
      </ol>
      {result.proposal ? (
        <p>
          Proposal: <span className="badge badge-warn">{result.proposal.decision}</span>{" "}
          <span className="font-semibold tabular-nums">{formatVnd(result.proposal.payout)}</span>
          <span className="text-sm text-zinc-500"> · approver {result.proposal.approver_role}</span>
        </p>
      ) : (
        <p className="text-sm text-zinc-500">No proposal is waiting on this claim.</p>
      )}
    </section>
  );
}
