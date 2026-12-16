import { JsonBlock } from "@/components/JsonBlock";
import type { RunEvent } from "@/lib/types";

/** One line of the live run: a tool call, its result, a gate stop or a paragraph of the answer. */
function Step({ step }: { step: RunEvent }) {
  switch (step.type) {
    case "tool_call":
      return (
        <code className="break-all text-sm">
          {step.data.name}({Object.values(step.data.arguments).map(String).join(", ")})
        </code>
      );
    case "tool_result":
      return (
        <details className="pl-4">
          <summary className="cursor-pointer text-xs text-zinc-500">output</summary>
          <JsonBlock value={step.data.output} />
        </details>
      );
    case "gate":
      return (
        <p className="pl-4 text-xs">
          <span className="badge badge-blocked">stopped by the gate</span> {step.data.name}
        </p>
      );
    case "token":
      return <p className="rounded border-l-4 border-blue-500 bg-zinc-50 px-3 py-2 dark:bg-zinc-950">{step.data.text}</p>;
    case "awaiting_approval":
      return <span className="badge badge-warn">Waiting for a reviewer</span>;
    default:
      return null;
  }
}

/** What the agent is doing right now, step by step. Stays on screen when a run fails. */
export function LiveRunPanel({ claimId, steps, running }: { claimId: string; steps: RunEvent[]; running: boolean }) {
  const current = steps.findLast((step) => step.type === "thinking");
  return (
    <section className="card">
      <h2 className="card-title">Agent run on {claimId}</h2>
      <ol className="flex flex-col gap-1">
        {steps
          .filter((step) => step.type !== "thinking")
          .map((step, index) => (
            <li key={index} className="min-w-0">
              <Step step={step} />
            </li>
          ))}
      </ol>
      <p role="status" className="mt-2 text-sm text-zinc-500">
        {running ? <span className="animate-pulse">{current?.data.text ?? "Connecting"}…</span> : "The run stopped here."}
      </p>
    </section>
  );
}
