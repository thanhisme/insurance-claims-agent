-- PostgreSQL schema (generated from the CSV files by make_schema.py, which has since been deleted)
-- Currency: VND, integers.
-- The ground truth (data/eval, data/golden) is NOT in this database, so the agent cannot read the answers.

CREATE TABLE customers (
  customer_id TEXT PRIMARY KEY,
  full_name TEXT,
  phone TEXT,
  national_id TEXT,
  date_of_birth DATE,
  city TEXT,
  customer_since TEXT
);

CREATE TABLE vehicles (
  vehicle_id TEXT PRIMARY KEY,
  customer_id TEXT REFERENCES customers(customer_id),
  plate TEXT,
  make TEXT,
  model TEXT,
  year INTEGER,
  market_value BIGINT,
  registered_use TEXT
);

CREATE TABLE policies (
  policy_id TEXT PRIMARY KEY,
  customer_id TEXT REFERENCES customers(customer_id),
  vehicle_id TEXT REFERENCES vehicles(vehicle_id),
  plan TEXT,
  start_date DATE,
  end_date DATE,
  status TEXT,
  terminated_date DATE,
  annual_limit BIGINT,
  annual_premium BIGINT
);

CREATE TABLE policy_coverages (
  coverage_id TEXT PRIMARY KEY,
  policy_id TEXT REFERENCES policies(policy_id),
  coverage_type TEXT,
  per_claim_limit BIGINT,
  deductible BIGINT,
  waiting_period_days INTEGER
);

CREATE TABLE adjusters (
  adjuster_id TEXT PRIMARY KEY,
  full_name TEXT,
  role TEXT,
  approval_limit BIGINT,
  active INTEGER
);

CREATE TABLE claims (
  claim_id TEXT PRIMARY KEY,
  policy_id TEXT REFERENCES policies(policy_id),
  incident_date DATE,
  reported_date DATE,
  incident_type TEXT,
  description TEXT,
  repair_parts_amount BIGINT,
  repair_labor_amount BIGINT,
  repair_quote_amount BIGINT,
  repair_garage TEXT,
  police_report_number TEXT,
  third_party_involved INTEGER,
  driver_license_valid_until TEXT,
  driver_alcohol_involved INTEGER,
  vehicle_used_for TEXT,
  status TEXT,
  fraud_flag INTEGER,
  assigned_adjuster_id TEXT
);

CREATE TABLE claim_events (
  event_id TEXT PRIMARY KEY,
  claim_id TEXT REFERENCES claims(claim_id),
  event_type TEXT,
  actor TEXT,
  occurred_at TIMESTAMP,
  detail TEXT
);

CREATE TABLE claim_payments (
  payment_id TEXT PRIMARY KEY,
  claim_id TEXT REFERENCES claims(claim_id),
  policy_id TEXT REFERENCES policies(policy_id),
  amount BIGINT,
  paid_at DATE,
  paid_by TEXT
);

CREATE TABLE claim_decisions (
  decision_id TEXT PRIMARY KEY,
  claim_id TEXT REFERENCES claims(claim_id),
  decided_by TEXT,
  decision TEXT,
  agent_proposed_payout BIGINT,
  final_payout BIGINT,
  reason TEXT,
  decided_at DATE
);

CREATE TABLE policy_clauses (
  clause_id TEXT PRIMARY KEY,
  chapter TEXT,
  title TEXT,
  content TEXT
);

CREATE TABLE business_rules (
  rule_id TEXT PRIMARY KEY,
  parent_rule_id TEXT,
  kind TEXT,
  name TEXT,
  condition TEXT,
  outcome TEXT,
  clause_refs TEXT,
  boundary_cases_required INTEGER,
  needs_pass INTEGER
);
