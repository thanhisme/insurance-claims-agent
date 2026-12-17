"use client";

import { useEffect, useRef, useState } from "react";

import { AssistantGuide } from "@/components/AssistantGuide";
import { AssistantIcon } from "@/components/AssistantIcon";
import { ChatComposer } from "@/components/ChatComposer";
import { ChatMessages, type Exchange } from "@/components/ChatMessages";
import * as api from "@/lib/api";
import type { ShownClaims, View } from "@/lib/types";

const SUGGESTIONS = ["Which claim has waited longest for approval?", "Filter the claims flagged as fraud"];
const CLAIM_SUGGESTION = "Summarize this claim";

/**
 * The read-only chat beside the page. Give it a new `key` per account so one person never sees another's answers.
 * It looks like a chat, but each question is answered on its own: earlier ones are only shown, not sent.
 */
export function CopilotPanel({
  accountId,
  view,
  openClaimId,
  onShow,
  onError,
}: {
  accountId: string;
  view: View;
  openClaimId: string | null;
  onShow: (shown: ShownClaims) => void;
  onError: (error: unknown) => void;
}) {
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [asking, setAsking] = useState(false);
  const pending = useRef<AbortController | null>(null);

  // A late answer must not reach the page after the account changed.
  useEffect(() => () => pending.current?.abort(), []);

  const ask = async (text: string) => {
    const id = exchanges.length;
    const settle = (answer: string, failed = false) =>
      setExchanges((list) => list.map((item) => (item.id === id ? { ...item, answer, failed } : item)));
    const controller = new AbortController();
    pending.current = controller;
    setAsking(true);
    setExchanges((list) => [...list, { id, question: text, answer: null }]);
    try {
      const reply = await api.askCopilot(accountId, { question: text, view, claim_id: openClaimId }, controller.signal);
      settle(reply.answer);
      if (reply.shown_claims) onShow(reply.shown_claims);
    } catch (caught) {
      if (controller.signal.aborted) return;
      settle("The question could not be answered.", true);
      onError(caught);
    } finally {
      setAsking(false);
    }
  };

  const suggestions = openClaimId ? [CLAIM_SUGGESTION, ...SUGGESTIONS] : SUGGESTIONS;
  return (
    <section className="card flex h-[70vh] flex-col !p-0 md:h-full md:rounded-none md:border-y-0 md:border-r-0">
      <header className="border-b border-zinc-200 px-4 py-3 dark:border-zinc-800">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <AssistantIcon className="size-4.5" />
          Assistant
        </h2>
        {openClaimId && <p className="text-xs text-zinc-500">Open claim: {openClaimId}</p>}
      </header>
      <ChatMessages exchanges={exchanges} intro={<AssistantGuide />} />
      <div className="flex flex-col gap-2 px-3 pb-3">
        <div className="flex flex-wrap gap-2">
          {suggestions.map((text) => (
            <button key={text} className="btn !rounded-full text-left !text-xs" disabled={asking} onClick={() => ask(text)}>
              {text}
            </button>
          ))}
        </div>
        <ChatComposer busy={asking} onSend={ask} />
        <p className="text-center text-xs text-zinc-500">Each question is answered on its own.</p>
      </div>
    </section>
  );
}
