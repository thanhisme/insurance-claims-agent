"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { ClaimTable } from "@/components/ClaimTable";
import { CopilotPanel } from "@/components/CopilotPanel";
import { DashboardPanel } from "@/components/DashboardPanel";
import { EventLog } from "@/components/EventLog";
import { EvidencePanel } from "@/components/EvidencePanel";
import { LiveRunPanel } from "@/components/LiveRunPanel";
import { ProposalList } from "@/components/ProposalList";
import { RunResultPanel } from "@/components/RunResultPanel";
import { ShownClaimsCard } from "@/components/ShownClaimsCard";
import { StatusCards } from "@/components/StatusCards";
import { STATUS_ORDER } from "@/components/statusStyles";
import * as api from "@/lib/api";
import { describeError } from "@/lib/errors";
import { describeDecision } from "@/lib/format";
import { followAgentRun } from "@/lib/runStream";
import type { AuditEvent, ClaimStatus, ClaimSummary, Decision, EvidenceRecord, Proposal, RunEvent, RunResult, ShownClaims, View } from "@/lib/types";

const VIEWS = [
  { id: "claims", label: "Work queue" },
  { id: "dashboard", label: "Reports" },
] as const satisfies readonly { id: View; label: string }[];

/**
 * Work through the queue or read the reports as one account.
 * Give it `key={accountId}`, so nothing loaded for one person is ever shown to the next.
 * @param accountId - the account in use, "" when none is chosen yet.
 * @param identity - the header control that shows or changes who is signed in.
 * @param startupError - a problem met before the workspace opened.
 */
export function Workspace({ accountId, identity, startupError = "" }: { accountId: string; identity: ReactNode; startupError?: string }) {
  const [view, setView] = useState<View>("claims");
  const [status, setStatus] = useState<ClaimStatus>("submitted");
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [shown, setShown] = useState<ShownClaims | null>(null);
  const [claims, setClaims] = useState<ClaimSummary[]>([]);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [runResult, setRunResult] = useState<{ claimId: string; result: RunResult } | null>(null);
  const [history, setHistory] = useState<{ claimId: string; events: AuditEvent[]; evidence: EvidenceRecord[] } | null>(null);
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

  // Leaving the account stops reading its live run.
  useEffect(() => {
    const reader = runReader;
    return () => reader.current?.abort();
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

  const showHistory = (claimId: string) =>
    guarded(async () => {
      const [events, evidence] = await Promise.all([api.listEvents(accountId, claimId), api.listEvidence(accountId, claimId)]);
      setHistory({ claimId, events, evidence });
    });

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
        await showHistory(claimId);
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

  const openStatus = (chosen: ClaimStatus) => {
    setStatus(chosen);
    setView("claims");
  };

  const openClaim = (claimId: string) => {
    // The table shows one state at a time, so move to the one holding this claim.
    const found = claims.find((claim) => claim.claim_id === claimId);
    if (found) setStatus(found.status);
    setView("claims");
    showHistory(claimId);
  };

  const decide = (claimId: string, action: () => Promise<Decision>) =>
    guarded(async () => {
      setNotice("");
      setNotice(describeDecision(await action()));
      await refresh(accountId);
      await showHistory(claimId);
    });

  const counts = Object.fromEntries(
    STATUS_ORDER.map((item) => [item, claims.filter((claim) => claim.status === item).length]),
  ) as Record<ClaimStatus, number>;

  return (
    // On wide screens the page fills the window, so the assistant beside it can run from the header to the bottom.
    <div className="lg:flex lg:h-dvh lg:flex-col">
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
        {identity}
      </header>
      {/* On narrow screens the assistant comes first, so the answer is next to the button that opened it. */}
      <div className="flex flex-col-reverse lg:min-h-0 lg:flex-1 lg:flex-row">
        <div className="min-w-0 flex-1 lg:overflow-y-auto">
          <main className="@container mx-auto max-w-7xl p-5">
            {(error || startupError) && (
              <p className="mb-5 rounded-lg bg-red-100 px-3 py-2 text-red-800 dark:bg-red-950 dark:text-red-300">
                {error || startupError}
              </p>
            )}
            {notice && (
              <p className="mb-5 rounded-lg bg-green-100 px-3 py-2 text-green-900 dark:bg-green-950 dark:text-green-300">
                {notice}
              </p>
            )}
            {!accountId && <p className="py-16 text-center text-zinc-500">Choose an account at the top right to start.</p>}
            {accountId && view === "dashboard" && (
              <div className="flex flex-col gap-5">
                {shown && <ShownClaimsCard shown={shown} onOpen={openClaim} onClear={() => setShown(null)} />}
                <DashboardPanel key={accountId} accountId={accountId} onError={showError} onOpenStatus={openStatus} />
              </div>
            )}
            {accountId && view === "claims" && (
              <div className="flex flex-col gap-5">
                <StatusCards counts={counts} selected={status} onSelect={setStatus} />
                <div className="grid grid-cols-1 items-start gap-5 @5xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
                  <ClaimTable
                    status={status}
                    claims={claims.filter((claim) => claim.status === status)}
                    busyClaimId={busyClaimId}
                    onRun={runAgent}
                    onSelect={showHistory}
                  />
                  {/* On narrow screens the decisions come first, above the long claim table. */}
                  <div className="order-first flex min-w-0 flex-col gap-5 @5xl:order-none">
                    {liveRun && (
                      <LiveRunPanel claimId={liveRun.claimId} steps={liveRun.steps} running={busyClaimId !== null} />
                    )}
                    <ProposalList
                      proposals={proposals}
                      onApprove={(claimId, amount) => decide(claimId, () => api.approve(accountId, claimId, amount))}
                      onReject={(claimId, reason) => decide(claimId, () => api.reject(accountId, claimId, reason))}
                      onShowClauses={showHistory}
                    />
                    {runResult && <RunResultPanel claimId={runResult.claimId} result={runResult.result} />}
                    {history && <EvidencePanel claimId={history.claimId} records={history.evidence} />}
                    {history && <EventLog claimId={history.claimId} events={history.events} />}
                  </div>
                </div>
              </div>
            )}
          </main>
        </div>
        {/* Hidden rather than removed, so closing the box keeps what was asked. */}
        {accountId && (
          <aside className={assistantOpen ? "p-5 pb-0 lg:min-h-0 lg:w-80 lg:shrink-0 lg:p-0 xl:w-[28rem]" : "hidden"}>
            <CopilotPanel
              key={accountId}
              accountId={accountId}
              view={view}
              openClaimId={view === "claims" ? (history?.claimId ?? null) : null}
              onShow={showClaims}
              onError={showError}
            />
          </aside>
        )}
      </div>
    </div>
  );
}
