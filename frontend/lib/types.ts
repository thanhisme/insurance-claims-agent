/** Shapes returned by the backend API (backend/src/claims_agent/api/schemas.py). */

export type Account = { user_id: string; full_name: string; role: string };

export type ClaimSummary = {
  claim_id: string;
  incident_type: string;
  description: string;
  repair_quote_amount: number;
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
