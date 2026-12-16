import type { Account, AuditEvent, ClaimSummary, Decision, Proposal, RunResult } from "./types";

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
 * Call the API as one account and return the parsed JSON.
 * @param path - the endpoint, for example "/claims".
 * @param accountId - the signed-in account id; omit for endpoints that need no sign-in.
 * @param body - JSON body; when given the request is a POST.
 * @throws ApiError when the server answers with an error status.
 */
async function call<T>(path: string, accountId?: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (accountId) headers[ACCOUNT_HEADER] = accountId;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(`${API_URL}${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new ApiError(response.status, detail.message ?? detail.detail ?? response.statusText, detail.code);
  }
  return response.json() as Promise<T>;
}

export const listAccounts = () => call<Account[]>("/accounts");
export const listClaims = (account: string) => call<ClaimSummary[]>("/claims", account);
export const runAgent = (account: string, claimId: string) => call<RunResult>(`/claims/${claimId}/run-agent`, account, {});
export const listProposals = (account: string) => call<Proposal[]>("/proposals", account);
export const listEvents = (account: string, claimId: string) => call<AuditEvent[]>(`/claims/${claimId}/events`, account);
export const approve = (account: string, claimId: string, amount?: number) =>
  call<Decision>(`/proposals/${claimId}/approve`, account, amount === undefined ? {} : { amount });
export const reject = (account: string, claimId: string, reason: string) =>
  call<Decision>(`/proposals/${claimId}/reject`, account, { reason });
