-- Tables of the claims system. Names are not qualified: the connection's search_path points at the configured schema.

CREATE TABLE IF NOT EXISTS audit_events (
  event_id BIGSERIAL PRIMARY KEY,
  claim_id TEXT NOT NULL,
  event_type TEXT NOT NULL,
  actor TEXT NOT NULL,
  occurred_at TIMESTAMP NOT NULL,
  detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_events_claim_idx ON audit_events (claim_id, event_id);

-- One waiting proposal per claim; the row is removed when a person decides.
CREATE TABLE IF NOT EXISTS pending_proposals (
  submit_order BIGSERIAL,
  claim_id TEXT PRIMARY KEY,
  decision TEXT NOT NULL,
  payout BIGINT NOT NULL,
  approver_role TEXT NOT NULL,
  primary_rule TEXT NOT NULL,
  clause_refs TEXT[] NOT NULL,
  explanation TEXT NOT NULL,
  submitted_by TEXT NOT NULL,
  submitted_at TIMESTAMP NOT NULL
);

-- Every decision is kept; the latest one of a claim is the one that counts.
CREATE TABLE IF NOT EXISTS review_decisions (
  decision_id BIGSERIAL PRIMARY KEY,
  claim_id TEXT NOT NULL,
  outcome TEXT NOT NULL,
  reviewer_id TEXT NOT NULL,
  reviewer_role TEXT NOT NULL,
  approved_amount BIGINT NOT NULL,
  proposed_amount BIGINT NOT NULL,
  reason TEXT NOT NULL,
  decided_at TIMESTAMP NOT NULL
);
CREATE INDEX IF NOT EXISTS review_decisions_claim_idx ON review_decisions (claim_id, decision_id);

-- The primary key is what makes a claim payable only once, even when two requests arrive together.
CREATE TABLE IF NOT EXISTS payments (
  claim_id TEXT PRIMARY KEY,
  amount BIGINT NOT NULL CHECK (amount > 0),
  approved_by TEXT NOT NULL,
  issued_by TEXT NOT NULL,
  issued_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS fraud_flags (
  claim_id TEXT PRIMARY KEY,
  flagged_at TIMESTAMP NOT NULL DEFAULT now()
);

-- One row per agent or assistant run, and per payment the gate stopped. claim_id is empty for assistant questions.
CREATE TABLE IF NOT EXISTS run_usage (
  usage_id BIGSERIAL PRIMARY KEY,
  occurred_at TIMESTAMP NOT NULL,
  kind TEXT NOT NULL,
  claim_id TEXT,
  actor TEXT NOT NULL,
  model_calls INTEGER NOT NULL,
  input_tokens BIGINT NOT NULL,
  output_tokens BIGINT NOT NULL,
  cost_usd DOUBLE PRECISION,
  blocked_calls INTEGER NOT NULL
);

-- One row per claim run that retrieved or cited a policy clause, with the wording as it was then.
CREATE TABLE IF NOT EXISTS run_evidence (
  evidence_id BIGSERIAL PRIMARY KEY,
  occurred_at TIMESTAMP NOT NULL,
  claim_id TEXT NOT NULL,
  actor TEXT NOT NULL,
  kind TEXT NOT NULL,
  retrieved JSONB NOT NULL,
  cited JSONB NOT NULL
);
