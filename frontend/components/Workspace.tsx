"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { AssistantButton } from "@/components/AssistantButton";
import { ClaimDetail, type DetailTab } from "@/components/ClaimDetail";
import { ClaimInfo } from "@/components/ClaimInfo";
import { ClaimTable } from "@/components/ClaimTable";
import { GuideLink } from "@/components/GuideLink";
import { CopilotPanel } from "@/components/CopilotPanel";
import { DashboardPanel } from "@/components/DashboardPanel";
import { DecisionForm } from "@/components/DecisionForm";
import { EventLog } from "@/components/EventLog";
import { EvidencePanel } from "@/components/EvidencePanel";
import { FraudRejectForm } from "@/components/FraudRejectForm";
import { RetryPaymentCard } from "@/components/RetryPaymentCard";
import { LiveRunPanel } from "@/components/LiveRunPanel";
import { MainTabs } from "@/components/MainTabs";
import { RunResultPanel } from "@/components/RunResultPanel";
import { ShownClaimsCard } from "@/components/ShownClaimsCard";
import { StatusCards } from "@/components/StatusCards";
import { STATUS_ORDER } from "@/components/statusStyles";
import * as api from "@/lib/api";
import { describeError } from "@/lib/errors";
import { describeDecision } from "@/lib/format";
import { followAgentRun } from "@/lib/runStream";
import type { AuditEvent, ClaimStatus, ClaimSummary, Decision, EvidenceRecord, Proposal, RunEvent, RunResult, ShownClaims, View } from "@/lib/types";
import { VIEWS } from "@/lib/views";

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
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tab, setTab] = useState<DetailTab>("claim");
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [shown, setShown] = useState<ShownClaims | null>(null);
  const [claims, setClaims] = useState<ClaimSummary[]>([]);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  // Both are kept per claim, so a slow answer about one claim can never show under another.
  const [runResults, setRunResults] = useState<Record<string, RunResult | null>>({});
  const [histories, setHistories] = useState<Record<string, { events: AuditEvent[]; evidence: EvidenceRecord[] }>>({});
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

  /** Read the claims and the proposals this account may see. */
  const loadLists = useCallback(async (account: string) => {
    const [loadedClaims, loadedProposals] = await Promise.all([api.listClaims(account), api.listProposals(account)]);
    setClaims(loadedClaims);
    setProposals(loadedProposals);
  }, []);

  /** Reload the claims and the proposals this account may see. */
  const refresh = useCallback((account: string) => guarded(() => loadLists(account)), [guarded, loadLists]);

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

  /** Load what the server kept about a claim: its audit trail, its clauses and its last agent run. */
  const loadHistory = (claimId: string) =>
    guarded(async () => {
      const [events, evidence, lastRun] = await Promise.all([
        api.listEvents(accountId, claimId),
        api.listEvidence(accountId, claimId),
        api.getLastRun(accountId, claimId),
      ]);
      setHistories((all) => ({ ...all, [claimId]: { events, evidence } }));
      // A run watched live on this page is complete, the copy read back lacks its time.
      setRunResults((all) => ({ ...all, [claimId]: all[claimId] ?? lastRun }));
    });

  /** Open a claim beside the table. */
  const selectClaim = (claimId: string) => {
    setSelectedId(claimId);
    setTab("claim");
    loadHistory(claimId);
  };

  const runAgent = (claimId: string) =>
    guarded(async () => {
      const reader = new AbortController();
      runReader.current = reader;
      selectClaim(claimId);
      setTab("run");
      setBusyClaimId(claimId);
      setLiveRun({ claimId, steps: [] });
      try {
        const addStep = (step: RunEvent) => setLiveRun((run) => run && { ...run, steps: [...run.steps, step] });
        const result = await followAgentRun(accountId, claimId, addStep, reader.signal);
        // A finished run is shown by its result; a failed one keeps its steps on screen.
        setLiveRun(null);
        setRunResults((all) => ({ ...all, [claimId]: result }));
        await refresh(accountId);
        await loadHistory(claimId);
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
    selectClaim(claimId);
  };

  const decide = (claimId: string, action: () => Promise<Decision>) =>
    guarded(async () => {
      setNotice("");
      try {
        setNotice(describeDecision(await action()));
      } catch (caught) {
        // The server may have stored the decision before it failed, so show what it holds now, then the error.
        await Promise.all([loadLists(accountId), loadHistory(claimId)]).catch(() => undefined);
        throw caught;
      }
      await refresh(accountId);
      await loadHistory(claimId);
    });

  const counts = Object.fromEntries(
    STATUS_ORDER.map((item) => [item, claims.filter((claim) => claim.status === item).length]),
  ) as Record<ClaimStatus, number>;

  /** The picked claim with its tabs, or a hint when none is picked. */
  const detail = () => {
    const claim = claims.find((item) => item.claim_id === selectedId);
    if (!claim) return <p className="card text-sm text-zinc-500">Pick a claim in the table to read it.</p>;
    const id = claim.claim_id;
    const proposal = proposals.find((item) => item.claim_id === id);
    const history = histories[id];
    const loading = <p className="text-sm text-zinc-500">Loading…</p>;
    const withAPerson = !claim.can_run && (claim.status === "waiting_approval" || claim.status === "fraud_review");
    return (
      <ClaimDetail
        claim={claim}
        active={tab}
        onSelect={setTab}
        decisionWaits={proposal !== undefined}
        views={{
          claim: (
            <div className="flex flex-col gap-3">
              {proposal ? (
                <DecisionForm
                  key={id}
                  proposal={proposal}
                  onApprove={(amount) => decide(id, () => api.approve(accountId, id, amount))}
                  onReject={(reason) => decide(id, () => api.reject(accountId, id, reason))}
                  onShowClauses={() => setTab("clauses")}
                />
              ) : claim.status === "approved_unpaid" ? (
                <RetryPaymentCard onRetry={() => decide(id, () => api.retryPayment(accountId, id))} />
              ) : claim.can_reject_flagged ? (
                <FraudRejectForm key={id} onReject={(reason) => decide(id, () => api.rejectFlagged(accountId, id, reason))} />
              ) : (
                withAPerson && <p className="item text-sm text-zinc-500">This claim waits for a person. Your role has nothing to decide here.</p>
              )}
              {claim.can_run && (
                <button className="btn btn-primary self-start" disabled={busyClaimId !== null} onClick={() => runAgent(id)}>
                  {busyClaimId === id ? "Working…" : "Run agent"}
                </button>
              )}
              <ClaimInfo claim={claim} />
            </div>
          ),
          run:
            liveRun?.claimId === id ? (
              <LiveRunPanel steps={liveRun.steps} running={busyClaimId === id} />
            ) : runResults[id] ? (
              <RunResultPanel result={runResults[id]} />
            ) : runResults[id] === null ? (
              <p className="text-sm text-zinc-500">The agent has not been run on this claim.</p>
            ) : (
              loading
            ),
          clauses: history ? <EvidencePanel records={history.evidence} /> : loading,
          history: history ? <EventLog events={history.events} /> : loading,
        }}
      />
    );
  };

  return (
    // From tablet width up the page fills the window: the table, the claim beside it and the assistant scroll on their own.
    <div className="md:flex md:h-dvh md:flex-col">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-zinc-200 bg-white px-5 py-3 dark:border-zinc-800 dark:bg-zinc-900">
        <h1 className="text-lg font-semibold">Claims agent</h1>
        <MainTabs view={view} onSelect={setView} />
        <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
          <GuideLink />
          {accountId && <AssistantButton open={assistantOpen} onToggle={() => setAssistantOpen((open) => !open)} />}
          {identity}
        </div>
      </header>
      {/* On narrow screens the assistant comes first, so the answer is next to the button that opened it. */}
      <div className="flex flex-col-reverse md:min-h-0 md:flex-1 md:flex-row">
        <div className="min-w-0 flex-1 md:overflow-y-auto">
          <main className={`@container mx-auto max-w-7xl p-4 ${view === "claims" ? "md:flex md:h-full md:flex-col" : ""}`}>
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
            {accountId && (
              <p className="mb-4 text-sm text-zinc-500">{VIEWS.find((item) => item.id === view)?.description}</p>
            )}
            {!accountId && <p className="py-16 text-center text-zinc-500">Choose an account at the top right to start.</p>}
            {accountId && view === "dashboard" && (
              <div className="flex flex-col gap-5">
                {shown && <ShownClaimsCard shown={shown} onOpen={openClaim} onClear={() => setShown(null)} />}
                <DashboardPanel key={accountId} accountId={accountId} onError={showError} onOpenStatus={openStatus} />
              </div>
            )}
            {accountId && view === "claims" && (
              <div className="flex flex-col gap-4 md:min-h-0 md:flex-1">
                <StatusCards counts={counts} selected={status} onSelect={setStatus} />
                {/* Side by side when there is room, else one above the other, each half of the height. */}
                <div className="grid grid-cols-1 gap-4 md:min-h-96 md:flex-1 md:grid-rows-2 md:@3xl:grid-rows-1 @3xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
                  <ClaimTable
                    status={status}
                    claims={claims.filter((claim) => claim.status === status)}
                    busyClaimId={busyClaimId}
                    openClaimId={selectedId}
                    decidable={new Set(proposals.map((item) => item.claim_id))}
                    onRun={runAgent}
                    onSelect={selectClaim}
                  />
                  {/* On a phone the claim comes above the long table, where the tap can be seen to work. */}
                  <div className="order-first flex min-w-0 flex-col md:order-none md:min-h-0">{detail()}</div>
                </div>
              </div>
            )}
          </main>
        </div>
        {/* Hidden rather than removed, so closing the box keeps what was asked. */}
        {accountId && (
          <aside className={assistantOpen ? "p-5 pb-0 md:min-h-0 md:w-80 md:shrink-0 md:p-0 xl:w-[28rem]" : "hidden"}>
            <CopilotPanel
              key={accountId}
              accountId={accountId}
              view={view}
              openClaimId={view === "claims" ? selectedId : null}
              onShow={showClaims}
              onError={showError}
            />
          </aside>
        )}
      </div>
    </div>
  );
}
