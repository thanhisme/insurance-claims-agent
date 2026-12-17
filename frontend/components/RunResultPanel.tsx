import { JsonBlock } from "@/components/JsonBlock";
import { formatUsd, formatVnd } from "@/lib/format";
import type { RunResult, RunTotals, TokenUse } from "@/lib/types";

const count = new Intl.NumberFormat("en-US");

/** The tokens of one model call, small beside the step it belongs to. */
function Tokens({ tokens }: { tokens: TokenUse | null }) {
  if (!tokens) return null;
  return (
    <span className="ml-auto whitespace-nowrap text-xs tabular-nums text-zinc-500">
      {count.format(tokens.input_tokens)} in · {count.format(tokens.output_tokens)} out
    </span>
  );
}

/** What the whole run used. */
function Totals({ totals }: { totals: RunTotals }) {
  const facts: [string, string][] = [
    ["Tokens in", count.format(totals.input_tokens)],
    ["Tokens out", count.format(totals.output_tokens)],
    ["Model calls", count.format(totals.model_calls)],
    ["Cost", formatUsd(totals.cost_usd)],
    ...(totals.seconds === null ? [] : [["Time", `${totals.seconds.toFixed(1)} s`] as [string, string]]),
  ];
  return (
    <dl className="mb-3 flex flex-wrap gap-x-4 gap-y-1">
      {facts.map(([label, value]) => (
        <div key={label}>
          <dt className="text-xs text-zinc-500">{label}</dt>
          <dd className="text-sm font-semibold tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** What the last agent run did: the answer, each tool call, and the proposal it produced. */
export function RunResultPanel({ result }: { result: RunResult }) {
  return (
    <div>
      {result.trace && <Totals totals={result.trace} />}
      <p className="mb-3 rounded border-l-4 border-blue-500 bg-zinc-50 px-3 py-2 dark:bg-zinc-950">{result.answer}</p>
      <ol className="mb-3 flex flex-col gap-2">
        {result.tool_calls.map((call, index) => (
          <li key={index} className="item">
            <div className="flex flex-wrap items-center gap-2">
              <code className="text-sm">{call.name}</code>
              {call.output.startsWith("BLOCKED") && <span className="badge badge-blocked">blocked by the gate</span>}
              <Tokens tokens={call.tokens} />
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
      {result.answer_tokens && (
        <p className="item mb-3 flex flex-wrap items-center gap-2 text-sm">
          Writing the answer <Tokens tokens={result.answer_tokens} />
        </p>
      )}
      {result.trace && <p className="mb-3 text-xs text-zinc-500">A step shows the tokens of the model call that chose it. The tool itself uses none.</p>}
      {result.proposal ? (
        <p>
          Proposal: <span className="badge badge-warn">{result.proposal.decision}</span>{" "}
          <span className="font-semibold tabular-nums">{formatVnd(result.proposal.payout)}</span>
          <span className="text-sm text-zinc-500"> · approver {result.proposal.approver_role}</span>
        </p>
      ) : (
        <p className="text-sm text-zinc-500">No proposal is waiting on this claim.</p>
      )}
    </div>
  );
}
