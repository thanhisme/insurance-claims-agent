import { useState } from "react";

const QUESTION_MAX_CHARS = 2000; // the backend refuses a longer question

/**
 * Where a question is typed. Enter sends it, Shift+Enter starts a new line.
 * @param busy - an answer is still on its way, so nothing can be sent yet.
 * @param onSend - gets the typed question, trimmed and never empty.
 */
export function ChatComposer({ busy, onSend }: { busy: boolean; onSend: (question: string) => void }) {
  const [text, setText] = useState("");
  const canSend = !busy && text.trim() !== "";
  const send = () => {
    if (!canSend) return;
    onSend(text.trim());
    setText("");
  };

  return (
    <form
      className="flex items-end gap-2 rounded-2xl border border-zinc-300 bg-zinc-50 py-1.5 pr-1.5 pl-3 focus-within:border-blue-500 dark:border-zinc-700 dark:bg-zinc-950"
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
    >
      <textarea
        className="field-sizing-content max-h-32 min-w-0 flex-1 resize-none bg-transparent py-1 text-sm outline-none"
        rows={1}
        aria-label="Question for the assistant"
        placeholder="Ask about claims…"
        maxLength={QUESTION_MAX_CHARS}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          // While an input method is still composing a character, Enter belongs to it.
          if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
          event.preventDefault();
          send();
        }}
      />
      <button
        type="submit"
        className="flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-full bg-blue-600 text-white disabled:cursor-not-allowed disabled:opacity-40"
        aria-label="Send"
        disabled={!canSend}
      >
        <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true">
          <path d="M12 19V5M5 12l7-7 7 7" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
    </form>
  );
}
