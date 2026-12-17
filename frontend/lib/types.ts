/** Shapes returned by the backend API (backend/src/claims_agent/api/schemas.py). */

export type Account = { user_id: string; full_name: string; role: string };

export type CustomerStatus = "in_review" | "paid" | "rejected" | "withdrawn";

export type MyClaim = {
  claim_id: string;
  incident_date: string;
  reported_date: string;
  incident_type: string;
  status: CustomerStatus;
  paid_amount: number | null;
};

export type MyClaims = { full_name: string; claims: MyClaim[] };

export type ClaimDetails = {
  policy_id: string;
  incident_date: string;
  reported_date: string;
  repair_parts_amount: number;
  repair_labor_amount: number;
  repair_garage: string;
  police_report_number: string;
  third_party_involved: boolean;
  driver_license_valid_until: string;
  driver_alcohol_involved: boolean;
  vehicle_used_for: string;
};

export type ClaimSummary = {
  claim_id: string;
  incident_type: string;
  description: string;
  repair_quote_amount: number;
  status: ClaimStatus;
  can_run: boolean;
  can_reject_flagged: boolean;
  amount: number | null;
  details: ClaimDetails;
};

export type PolicyClause = { clause_id: string; title: string; text: string };

/** `by_system`: code added it because of the rules it applied, not the model. */
export type CitedClause = PolicyClause & { by_system: boolean };

export type RetrievedClause = PolicyClause & { query: string; score: number };

export type EvidenceRecord = {
  occurred_at: string;
  actor: string;
  kind: string;
  retrieved_clauses: RetrievedClause[];
  cited_clauses: CitedClause[];
};

/** What one model call used. */
export type TokenUse = { input_tokens: number; output_tokens: number };

/** `tokens` belong to the model call that asked for the tool; the tool itself uses none. */
export type ToolCall = { name: string; arguments: Record<string, unknown>; output: string; tokens: TokenUse | null };

export type Proposal = {
  claim_id: string;
  decision: string;
  payout: number;
  approver_role: string;
  primary_rule: string;
  clause_refs: string[];
  explanation: string;
  submitted_by: string;
  submitted_at: string;
};

/** Totals of one run; `seconds` is null for a run read back later. */
export type RunTotals = TokenUse & { model_calls: number; seconds: number | null; cost_usd: number | null };

export type RunResult = {
  answer: string;
  tool_calls: ToolCall[];
  proposal: Proposal | null;
  trace: RunTotals | null;
  answer_tokens: TokenUse | null;
};

/** One server-sent event of an agent run (backend/src/claims_agent/streaming/run_events.py). */
export type RunEvent =
  | { type: "thinking"; data: { text: string } }
  | { type: "tool_call"; data: { name: string; arguments: Record<string, unknown> } }
  | { type: "tool_result" | "gate"; data: { name: string; output: string } }
  | { type: "token"; data: { text: string } }
  | { type: "awaiting_approval"; data: Proposal }
  | { type: "done"; data: RunResult }
  | { type: "error"; data: { message: string } };

export type Payment = { status: string; amount: number; message: string };

export type Decision = {
  claim_id: string;
  outcome: string;
  reviewer_id: string;
  approved_amount: number;
  proposed_amount: number;
  modified: boolean;
  reason: string;
  decided_at: string;
  payment: Payment | null;
};

export type AuditEvent = { event_type: string; actor: string; occurred_at: string; detail: string };

export type ClaimStatus =
  | "submitted"
  | "waiting_approval"
  | "approved_unpaid"
  | "paid"
  | "rejected"
  | "fraud_review"
  | "withdrawn";

export type DayUsage = {
  day: string;
  runs: number;
  model_calls: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number | null;
};

export type Dashboard = {
  status_counts: Record<ClaimStatus, number>;
  decided: number;
  auto_approved: number;
  approved_by_person: number;
  rejected: number;
  modified_share: number | null;
  average_days_to_decision: number | null;
  guardrail_flags: number;
  queue: { claim_id: string; decision: string; payout: number; approver_role: string; waiting_seconds: number }[];
  blocked_actions: number;
  usage_by_day: DayUsage[];
};

export type View = "claims" | "dashboard";

/** A list of claims the assistant asks the page to show. */
export type ShownClaims = { status: ClaimStatus | null; fraud_flagged: boolean; claim_ids: string[] };

export type CopilotReply = { answer: string; shown_claims: ShownClaims | null; tool_names: string[] };
