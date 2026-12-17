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
  amount: number | null;
  details: ClaimDetails;
};

export type CitedClause = { clause_id: string; title: string; text: string };

export type RetrievedClause = CitedClause & { query: string; score: number };

export type EvidenceRecord = {
  occurred_at: string;
  actor: string;
  kind: string;
  retrieved_clauses: RetrievedClause[];
  cited_clauses: CitedClause[];
};

export type ToolCall = { name: string; arguments: Record<string, unknown>; output: string };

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

export type RunResult = { answer: string; tool_calls: ToolCall[]; proposal: Proposal | null };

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
