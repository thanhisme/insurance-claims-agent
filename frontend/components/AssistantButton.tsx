import { AssistantIcon } from "@/components/AssistantIcon";
import { HoverTip } from "@/components/HoverTip";

/**
 * The header's icon button that opens and closes the assistant.
 * @param open - the assistant is showing.
 * @param onToggle - open or close it.
 */
export function AssistantButton({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  return (
    <div className="group relative">
      <button
        className={`flex size-8 cursor-pointer items-center justify-center rounded-full border ${
          open
            ? "border-blue-600 bg-blue-600 text-white"
            : "border-zinc-300 bg-white hover:border-blue-500 dark:border-zinc-700 dark:bg-zinc-900"
        }`}
        aria-label="Assistant"
        aria-describedby="assistant-help"
        aria-expanded={open}
        onClick={onToggle}
      >
        <AssistantIcon className="size-4.5" />
      </button>
      <HoverTip id="assistant-help">
        {open ? "Hide the assistant." : "Assistant: ask about your claims. It only reads and filters."}
      </HoverTip>
    </div>
  );
}
