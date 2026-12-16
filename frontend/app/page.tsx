"use client";

import { useCallback, useEffect, useState } from "react";

import { AccountPicker } from "@/components/AccountPicker";
import { ClaimList } from "@/components/ClaimList";
import { EventLog } from "@/components/EventLog";
import { ProposalList } from "@/components/ProposalList";
import { RunResultPanel } from "@/components/RunResultPanel";
import * as api from "@/lib/api";
import type { Account, AuditEvent, ClaimSummary, Proposal, RunResult } from "@/lib/types";

const ACCOUNT_STORAGE_KEY = "claims-agent-account";

/** Turn any thrown value into a short line for the error banner. */
function describeError(error: unknown): string {
  if (error instanceof api.ApiError) {
    return error.code ? `${error.code}: ${error.message}` : error.message;
  }
  return error instanceof Error ? error.message : String(error);
}

/** The single page: pick an account, run the agent on a claim, then decide proposals. */
export default function Home() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [accountId, setAccountId] = useState("");
  const [claims, setClaims] = useState<ClaimSummary[]>([]);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [runResult, setRunResult] = useState<{ claimId: string; result: RunResult } | null>(null);
  const [events, setEvents] = useState<{ claimId: string; items: AuditEvent[] } | null>(null);
  const [busyClaimId, setBusyClaimId] = useState<string | null>(null);
  const [error, setError] = useState("");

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
    localStorage.setItem(ACCOUNT_STORAGE_KEY, id);
    setAccountId(id);
    setClaims([]);
    setProposals([]);
    setRunResult(null);
    setEvents(null);
  };

  const showEvents = (claimId: string) =>
    guarded(async () => setEvents({ claimId, items: await api.listEvents(accountId, claimId) }));

  const runAgent = (claimId: string) =>
    guarded(async () => {
      setBusyClaimId(claimId);
      try {
        setRunResult({ claimId, result: await api.runAgent(accountId, claimId) });
        await refresh(accountId);
        await showEvents(claimId);
      } finally {
        setBusyClaimId(null);
      }
    });

  const decide = (claimId: string, action: () => Promise<unknown>) =>
    guarded(async () => {
      await action();
      await refresh(accountId);
      await showEvents(claimId);
    });

  return (
    <>
      <header className="topbar">
        <h1>Claims agent</h1>
        <AccountPicker accounts={accounts} value={accountId} onChange={chooseAccount} />
      </header>
      <main>
        {error && <p className="error">{error}</p>}
        {!accountId && <p className="empty-state">Choose an account at the top right to start.</p>}
        {accountId && (
          <div className="columns">
            <div>
              <ClaimList claims={claims} busyClaimId={busyClaimId} onRun={runAgent} onSelect={showEvents} />
            </div>
            <div>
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
      </main>
    </>
  );
}
