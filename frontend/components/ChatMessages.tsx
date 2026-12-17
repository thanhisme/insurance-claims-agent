import { useEffect, useRef } from "react";
import Markdown from "react-markdown";

/** One question and what came back for it; `answer` is null while the assistant is still working. */
export type Exchange = { id: number; question: string; answer: string | null; failed?: boolean };

// Links and pictures are dropped: claim text is untrusted, and either one could send data to another site.
const BLOCKED_ELEMENTS = ["a", "img"];

const BUBBLE = "max-w-[85%] rounded-2xl px-3 py-2 text-sm break-words";
const ASSISTANT_BUBBLE = `${BUBBLE} self-start rounded-bl-sm bg-zinc-100 dark:bg-zinc-800`;
// The model writes Markdown; these give its paragraphs, lists and code their spacing back.
const MARKDOWN_STYLE =
  "[&>*+*]:mt-2 [&_ul]:list-disc [&_ul]:pl-4 [&_ol]:list-decimal [&_ol]:pl-4 [&_li+li]:mt-1 [&_code]:font-mono [&_code]:text-xs [&_pre]:overflow-x-auto";

/** Three dots that move while an answer is on its way. */
function Typing() {
  return (
    <span className="flex gap-1 py-1.5" role="status" aria-label="The assistant is answering">
      {["", "[animation-delay:150ms]", "[animation-delay:300ms]"].map((delay) => (
        <span key={delay} className={`size-1.5 animate-bounce rounded-full bg-zinc-400 ${delay}`} />
      ))}
    </span>
  );
}

/**
 * The conversation as chat bubbles: questions on the right, answers on the left, newest at the bottom.
 * @param exchanges - what was asked so far, oldest first.
 * @param intro - stays above the conversation, for the person to scroll back to.
 */
export function ChatMessages({ exchanges, intro }: { exchanges: Exchange[]; intro: React.ReactNode }) {
  const list = useRef<HTMLDivElement>(null);

  // Bring the newest question to the top once there is something new, so a long answer is read from its start.
  useEffect(() => {
    const box = list.current;
    const newest = exchanges.length > 0 ? box?.lastElementChild : null;
    if (box && newest) box.scrollTop += newest.getBoundingClientRect().top - box.getBoundingClientRect().top;
  }, [exchanges]);

  return (
    <div ref={list} className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-4 py-3" aria-live="polite">
      {/* The box keeps its own height, so a long conversation scrolls instead of squeezing it. */}
      <div className="shrink-0">{intro}</div>
      {exchanges.map((item, index) => (
        // mt-auto keeps a short conversation at the bottom, next to where one types.
        <div key={item.id} className={`flex shrink-0 flex-col gap-2 ${index === 0 ? "mt-auto" : ""}`}>
          <p className={`${BUBBLE} self-end rounded-br-sm bg-blue-600 whitespace-pre-wrap text-white`}>{item.question}</p>
          <div
            className={`${ASSISTANT_BUBBLE} ${MARKDOWN_STYLE} ${item.failed ? "text-red-600 dark:text-red-400" : ""}`}
          >
            {item.answer === null ? (
              <Typing />
            ) : (
              <Markdown disallowedElements={BLOCKED_ELEMENTS} unwrapDisallowed>
                {item.answer}
              </Markdown>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
