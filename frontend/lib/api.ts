import { supabase } from "./supabase";
import type { Account, AuditEvent, ClaimSummary, CopilotReply, Dashboard, Decision, EvidenceRecord, MyClaims, Proposal, RunResult, View } from "./types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const ACCOUNT_HEADER = "X-Account-Id";

/** An error answer from the API, with the machine-readable `code` when the backend sent one. */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public code?: string,
  ) {
    super(message);
  }
}

/**
 * The headers that say who is calling: the Supabase access token when sign-in is on, else the chosen account id.
 * @param accountId - the account in use; only sent in development.
 */
async function identityHeaders(accountId?: string): Promise<Record<string, string>> {
  if (!supabase) return accountId ? { [ACCOUNT_HEADER]: accountId } : {};
  // getSession renews an expired token before returning it.
  const { data } = await supabase.auth.getSession();
  return data.session ? { Authorization: `Bearer ${data.session.access_token}` } : {};
}

/**
 * Call the API as one account and return the parsed JSON.
 * @param path - the endpoint, for example "/claims".
 * @param accountId - the signed-in account id; omit for endpoints that need no sign-in.
 * @param body - JSON body; when given the request is a POST.
 * @param signal - stops waiting for the answer.
 * @throws ApiError when the server answers with an error status.
 */
async function call<T>(path: string, accountId?: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const headers = await identityHeaders(accountId);
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(`${API_URL}${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });
  await throwIfRefused(response);
  return response.json() as Promise<T>;
}

/** Throw an ApiError carrying the server's message when the answer has an error status. */
async function throwIfRefused(response: Response): Promise<void> {
  if (response.ok) return;
  const detail = await response.json().catch(() => ({}));
  throw new ApiError(response.status, detail.message ?? detail.detail ?? response.statusText, detail.code);
}

/**
 * Start an agent run whose steps arrive as server-sent events.
 * EventSource cannot send the account header, so the stream is read from a fetch response.
 * @param accountId - the signed-in account id.
 * @param claimId - the claim the agent should handle.
 * @param signal - stops reading; the run itself finishes on the server.
 * @returns the open response whose body is the event stream.
 * @throws ApiError when the server refuses the run.
 */
export async function openRunStream(accountId: string, claimId: string, signal: AbortSignal): Promise<Response> {
  const response = await fetch(`${API_URL}/claims/${claimId}/run-agent/stream`, {
    method: "POST",
    headers: await identityHeaders(accountId),
    signal,
  });
  await throwIfRefused(response);
  return response;
}

export const listAccounts = () => call<Account[]>("/accounts");
export const getSignedInAccount = () => call<Account>("/me");
export const getMyClaims = () => call<MyClaims>("/my/claims");
export const listClaims = (account: string) => call<ClaimSummary[]>("/claims", account);
export const getDashboard = (account: string) => call<Dashboard>("/dashboard", account);
export const listProposals = (account: string) => call<Proposal[]>("/proposals", account);
export const listEvents = (account: string, claimId: string) => call<AuditEvent[]>(`/claims/${claimId}/events`, account);
export const getLastRun = (account: string, claimId: string) => call<RunResult | null>(`/claims/${claimId}/last-run`, account);
export const listEvidence = (account: string, claimId: string) =>
  call<EvidenceRecord[]>(`/claims/${claimId}/evidence`, account);
export const approve = (account: string, claimId: string, amount?: number) =>
  call<Decision>(`/proposals/${claimId}/approve`, account, amount === undefined ? {} : { amount });
export const reject = (account: string, claimId: string, reason: string) =>
  call<Decision>(`/proposals/${claimId}/reject`, account, { reason });
export const retryPayment = (account: string, claimId: string) =>
  call<Decision>(`/claims/${claimId}/retry-payment`, account, {});
export const rejectFlagged = (account: string, claimId: string, reason: string) =>
  call<Decision>(`/claims/${claimId}/reject-flagged`, account, { reason });
export const askCopilot = (
  account: string,
  question: { question: string; view: View; claim_id: string | null },
  signal: AbortSignal,
) => call<CopilotReply>("/copilot/ask", account, question, signal);
