"use client";

import { useEffect, useRef, useState } from "react";

import * as api from "@/lib/api";
import type { ShownClaims, View } from "@/lib/types";

const QUESTION_MAX_CHARS = 2000; // the backend refuses a longer question
const SUGGESTIONS = ["Which claim has waited longest for approval?", "Filter the claims flagged as fraud"];
const CLAIM_SUGGESTION = "Summarize this claim";

type Exchange = { id: number; question: string; answer: string | null; failed?: boolean };

/**
 * The read-only Q&A box beside the page. Give it a new `key` per account so one person never sees another's answers.
 * Each question is answered on its own; the list below only shows what was asked before.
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
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const pending = useRef<AbortController | null>(null);
  const history = useRef<HTMLUListElement>(null);

  // The box scrolls on its own, so bring the newest question to its top once there is something new to read.
  useEffect(() => {
    const list = history.current;
    const newest = list?.lastElementChild;
    if (list && newest) list.scrollTop += newest.getBoundingClientRect().top - list.getBoundingClientRect().top;
  }, [exchanges]);

  // A late answer must not reach the page after the account changed.
  useEffect(() => () => pending.current?.abort(), []);

  const ask = async (text: string) => {
    const id = exchanges.length;
    const settle = (answer: string, failed = false) =>
      setExchanges((list) => list.map((item) => (item.id === id ? { ...item, answer, failed } : item)));
    const controller = new AbortController();
    pending.current = controller;
    setAsking(true);
    setQuestion("");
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
    <section className="card flex h-full flex-col lg:rounded-none lg:border-y-0 lg:border-r-0">
      <h2 className="card-title">Assistant</h2>
      <p className="mb-3 text-xs text-zinc-500">
        It only reads and filters; it cannot approve or pay.
        {openClaimId && <> Open claim: {openClaimId}.</>}
      </p>
      <ul
        ref={history}
        className="mb-3 flex max-h-[50vh] flex-col gap-3 overflow-y-auto lg:max-h-none lg:min-h-0 lg:flex-1"
        aria-live="polite"
      >
        {exchanges.map((item) => (
          <li key={item.id} className="text-sm">
            <p className="font-semibold">{item.question}</p>
            <p className={`mt-1 whitespace-pre-wrap ${item.failed ? "text-red-600 dark:text-red-400" : ""}`}>
              {item.answer ?? "Looking…"}
            </p>
          </li>
        ))}
      </ul>
      <div className="mb-3 flex flex-wrap gap-2">
        {suggestions.map((text) => (
          <button key={text} className="btn text-left" disabled={asking} onClick={() => ask(text)}>
            {text}
          </button>
        ))}
      </div>
      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (question.trim() && !asking) ask(question.trim());
        }}
      >
        <input
          className="field flex-1"
          aria-label="Question for the assistant"
          placeholder="Ask about claims…"
          maxLength={QUESTION_MAX_CHARS}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
        />
        <button className="btn btn-primary" type="submit" disabled={asking || !question.trim()}>
          Ask
        </button>
      </form>
    </section>
  );
}
