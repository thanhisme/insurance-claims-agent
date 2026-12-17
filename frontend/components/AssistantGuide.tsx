const STEPS = [
  { title: "Ask for figures.", example: "“How many claims wait for approval?”" },
  { title: "Ask about one claim.", example: "Open it in the work queue, then ask “Summarize this claim”, or type its id." },
  { title: "Ask for a list.", example: "“Show the rejected claims.” The list opens on the Reports tab." },
];

/** What the assistant can do and how to ask it, shown above the conversation. */
export function AssistantGuide() {
  return (
    <section className="rounded-xl border border-zinc-200 p-3 text-sm dark:border-zinc-800">
      <h3 className="font-semibold">How to use the assistant</h3>
      <ol className="mt-2 list-decimal space-y-2 pl-4">
        {STEPS.map((step) => (
          <li key={step.title}>
            <span className="font-medium">{step.title}</span> <span className="text-zinc-600 dark:text-zinc-400">{step.example}</span>
          </li>
        ))}
      </ol>
      <p className="mt-3 text-xs text-zinc-500">
        It cannot approve, reject, pay or change anything. It does not remember earlier questions, so say which claim you
        mean. Enter sends; Shift+Enter starts a new line.
      </p>
    </section>
  );
}
