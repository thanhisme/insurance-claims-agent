"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { AccountPicker } from "@/components/AccountPicker";
import { ClaimList } from "@/components/ClaimList";
import { CopilotPanel } from "@/components/CopilotPanel";
import { DashboardPanel } from "@/components/DashboardPanel";
import { EventLog } from "@/components/EventLog";
import { LiveRunPanel } from "@/components/LiveRunPanel";
import { ProposalList } from "@/components/ProposalList";
import { RunResultPanel } from "@/components/RunResultPanel";
import { ShownClaimsCard } from "@/components/ShownClaimsCard";
import * as api from "@/lib/api";
import { describeDecision } from "@/lib/format";
import { followAgentRun } from "@/lib/runStream";
import type { Account, AuditEvent, ClaimSummary, Decision, Proposal, RunEvent, RunResult, ShownClaims, View } from "@/lib/types";

const ACCOUNT_STORAGE_KEY = "claims-agent-account";
const VIEWS = [
  { id: "claims", label: "Claims" },
  { id: "dashboard", label: "Dashboard" },
] as const satisfies readonly { id: View; label: string }[];

/** Turn any thrown value into a short line for the error banner. */
function describeError(error: unknown): string {
  if (error instanceof api.ApiError) {
    return error.code ? `${error.code}: ${error.message}` : error.message;
  }
  return error instanceof Error ? error.message : String(error);
}

/** The single page: pick an account, then work on claims or look at the dashboard. */
export default function Home() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [accountId, setAccountId] = useState("");
  const [view, setView] = useState<View>("claims");
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [shown, setShown] = useState<ShownClaims | null>(null);
  const [claims, setClaims] = useState<ClaimSummary[]>([]);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [runResult, setRunResult] = useState<{ claimId: string; result: RunResult } | null>(null);
  const [events, setEvents] = useState<{ claimId: string; items: AuditEvent[] } | null>(null);
  const [busyClaimId, setBusyClaimId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [liveRun, setLiveRun] = useState<{ claimId: string; steps: RunEvent[] } | null>(null);
  const runReader = useRef<AbortController | null>(null);

  /** Run an API action; clear the banner when it works, show the failure there when it does not. */
  const guarded = useCallback(async (action: () => Promise<void>) => {
    try {
      await action();
      setError("");
    } catch (caught) {
      setError(describeError(caught));
    }
  }, []);

  /** Reload the claims and the proposals this account may see. */
  const refresh = useCallback(
    (account: string) =>
      guarded(async () => {
        const [loadedClaims, loadedProposals] = await Promise.all([
          api.listClaims(account),
          api.listProposals(account),
        ]);
        setClaims(loadedClaims);
        setProposals(loadedProposals);
      }),
    [guarded],
  );

  const showError = useCallback((caught: unknown) => setError(describeError(caught)), []);

  useEffect(() => {
    api
      .listAccounts()
      .then((loaded) => {
        setAccounts(loaded);
        setAccountId(localStorage.getItem(ACCOUNT_STORAGE_KEY) ?? "");
      })
      .catch((caught) => setError(describeError(caught)));
  }, []);

  useEffect(() => {
    if (!accountId) return;
    Promise.all([api.listClaims(accountId), api.listProposals(accountId)])
      .then(([loadedClaims, loadedProposals]) => {
        setClaims(loadedClaims);
        setProposals(loadedProposals);
      })
      .catch((caught) => setError(describeError(caught)));
  }, [accountId]);

  const chooseAccount = (id: string) => {
    runReader.current?.abort();
    setLiveRun(null);
    localStorage.setItem(ACCOUNT_STORAGE_KEY, id);
    setAccountId(id);
    setClaims([]);
    setProposals([]);
    setRunResult(null);
    setEvents(null);
    setShown(null);
    setNotice("");
  };

  const showEvents = (claimId: string) =>
    guarded(async () => setEvents({ claimId, items: await api.listEvents(accountId, claimId) }));

  const runAgent = (claimId: string) =>
    guarded(async () => {
      const reader = new AbortController();
      runReader.current = reader;
      setBusyClaimId(claimId);
      setRunResult(null);
      setLiveRun({ claimId, steps: [] });
      try {
        const addStep = (step: RunEvent) => setLiveRun((run) => run && { ...run, steps: [...run.steps, step] });
        const result = await followAgentRun(accountId, claimId, addStep, reader.signal);
        // A finished run is shown by the result panel; a failed one keeps its steps on screen.
        setLiveRun(null);
        setRunResult({ claimId, result });
        await refresh(accountId);
        await showEvents(claimId);
      } catch (caught) {
        if (!reader.signal.aborted) throw caught;
      } finally {
        setBusyClaimId(null);
      }
    });

  const showClaims = (matching: ShownClaims) => {
    setShown(matching);
    setView("dashboard");
  };

  const openClaim = (claimId: string) => {
    setView("claims");
    showEvents(claimId);
  };

  const decide = (claimId: string, action: () => Promise<Decision>) =>
    guarded(async () => {
      setNotice("");
      setNotice(describeDecision(await action()));
      await refresh(accountId);
      await showEvents(claimId);
    });

  return (
    <>
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-zinc-200 bg-white px-5 py-3 dark:border-zinc-800 dark:bg-zinc-900">
        <h1 className="text-lg font-semibold">Claims agent</h1>
        <nav className="mr-auto flex gap-2">
          {VIEWS.map((item) => (
            <button
              key={item.id}
              className={`btn ${view === item.id ? "btn-primary" : ""}`}
              aria-current={view === item.id ? "page" : undefined}
              onClick={() => setView(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>
        {accountId && (
          <button className="btn" aria-expanded={assistantOpen} onClick={() => setAssistantOpen((open) => !open)}>
            {assistantOpen ? "Hide assistant" : "Assistant"}
          </button>
        )}
        <AccountPicker accounts={accounts} value={accountId} onChange={chooseAccount} />
      </header>
      <main className={`mx-auto p-5 ${assistantOpen ? "max-w-[90rem]" : "max-w-6xl"}`}>
        {error && (
          <p className="mb-5 rounded-lg bg-red-100 px-3 py-2 text-red-800 dark:bg-red-950 dark:text-red-300">{error}</p>
        )}
        {notice && (
          <p className="mb-5 rounded-lg bg-green-100 px-3 py-2 text-green-900 dark:bg-green-950 dark:text-green-300">
            {notice}
          </p>
        )}
        {/* On narrow screens the assistant comes first, so the answer is next to the button that opened it. */}
        <div className="flex flex-col-reverse gap-5 lg:flex-row lg:items-start">
          <div className="min-w-0 flex-1">
            {!accountId && <p className="py-16 text-center text-zinc-500">Choose an account at the top right to start.</p>}
            {accountId && view === "dashboard" && (
              <div className="flex flex-col gap-5">
                {shown && <ShownClaimsCard shown={shown} onOpen={openClaim} onClear={() => setShown(null)} />}
                <DashboardPanel key={accountId} accountId={accountId} onError={showError} />
              </div>
            )}
            {accountId && view === "claims" && (
              <div className="grid grid-cols-1 items-start gap-5 md:grid-cols-2">
                <ClaimList claims={claims} busyClaimId={busyClaimId} onRun={runAgent} onSelect={showEvents} />
                {/* On narrow screens the decisions come first, above the long claim list. */}
                <div className="order-first flex flex-col gap-5 md:order-none">
                  {liveRun && (
                    <LiveRunPanel claimId={liveRun.claimId} steps={liveRun.steps} running={busyClaimId !== null} />
                  )}
                  <ProposalList
                    proposals={proposals}
                    onApprove={(claimId, amount) => decide(claimId, () => api.approve(accountId, claimId, amount))}
                    onReject={(claimId, reason) => decide(claimId, () => api.reject(accountId, claimId, reason))}
                  />
                  {runResult && <RunResultPanel claimId={runResult.claimId} result={runResult.result} />}
                  {events && <EventLog claimId={events.claimId} events={events.items} />}
                </div>
              </div>
            )}
          </div>
          {/* Hidden rather than removed, so closing the box keeps what was asked. */}
          {accountId && (
            <aside className={assistantOpen ? "lg:w-80 lg:shrink-0" : "hidden"}>
              <CopilotPanel
                key={accountId}
                accountId={accountId}
                view={view}
                openClaimId={view === "claims" ? (events?.claimId ?? null) : null}
                onShow={showClaims}
                onError={showError}
              />
            </aside>
          )}
        </div>
      </main>
    </>
  );
}
