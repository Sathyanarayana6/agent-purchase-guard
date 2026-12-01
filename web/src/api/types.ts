// Mirrors the BFF / guard response shapes (bff/app.py, guard/app.py).

export type Outcome = "APPROVE" | "STEP_UP" | "DECLINE";

export const CATEGORIES = [
  "grocery",
  "dining",
  "travel",
  "electronics",
  "gift_cards",
  "crypto",
  "subscriptions",
  "fuel",
] as const;
export type Category = (typeof CATEGORIES)[number];

export interface Persona {
  id: string;
  name: string;
  role: "cardholder" | "analyst";
}

export interface Decision {
  id: number;
  created_at: string;
  request_id: string;
  agent_id: string;
  cardholder_id: string;
  merchant_id: string;
  merchant_name: string;
  category: string;
  amount: number;
  outcome: Outcome;
  reasons: string[];
  risk_score: number | null;
  model_version: string | null;
  ml_available: boolean;
  latency_ms: number;
  explanation: string | null;
  cardholder_response: "CONFIRMED" | "REJECTED" | null;
  reviewed_at: string | null;
  review_note: string | null;
}

export interface Rules {
  max_per_purchase: number;
  max_per_day: number;
  confirm_above: number;
  allowed_categories: string[];
}

export interface Pause {
  agent_id: string;
  scope: string;
  reason: string;
  created_at: string;
}

export interface CardholderView {
  id: string;
  name: string;
  usual_amount: number;
  home_country: string;
  rules: Rules;
  default_rules: Rules;
  spent_today: number;
  agents: { id: string; name: string; pause: Pause | null }[];
}

export interface Home extends CardholderView {
  pending_approvals: Decision[];
  recent: Decision[];
}

export interface Page<T> {
  items: T[];
  next_before_id: number | null;
}

export interface TimeBucket {
  start: string;
  APPROVE: number;
  STEP_UP: number;
  DECLINE: number;
}

export interface Health {
  bff: string;
  status?: string;
  customer?: string;
  scorer: { status: string; version?: string; model?: string };
}

export interface Overview {
  counts: Record<Outcome, number>;
  rates: Record<Outcome, number>;
  total: number;
  latency_p50_ms: number;
  latency_p95_ms: number;
  ml_unavailable: number;
  timeseries: TimeBucket[];
  bucket_minutes: number;
  top_decline_reasons: { reason: string; count: number }[];
  health: Health;
}

export interface DecisionDetail extends Decision {
  merchant_blocked: boolean;
  cardholder_history: Decision[];
}

export interface Queue {
  waiting_on_cardholder: Decision[];
  suspicious_declines: Decision[];
}

export interface AgentRow {
  id: string;
  name: string;
  registered: boolean;
  cardholders: string[];
  total: number;
  approve: number;
  step_up: number;
  decline: number;
  bad_signature: number;
  last_seen: string | null;
  pauses: Pause[];
}

export interface ModelVersion {
  version: string;
  created: number;
  production: boolean;
  gate: string;
  metrics: Record<string, number>;
}

export interface DriftFeature {
  feature: string;
  psi: number;
  drift: boolean;
  reference_mean: number;
  current_mean: number;
}

export interface ModelInfo {
  scorer: { status: string; version?: string };
  versions: ModelVersion[];
  eval: (Record<string, number | string | boolean> & { version: string; passed: boolean }) | null;
  drift: {
    drifted_features: string[];
    drift_share: number;
    retrain_recommended: boolean;
    features: DriftFeature[];
    fraud_rate?: { reference: number; current: number };
  } | null;
}

export interface BlockedMerchant {
  merchant_id: string;
  merchant_name: string;
  reason: string;
  created_at: string;
}

// Agent chat stream events (bff/app.py _agent_events)
export type AgentStep =
  | { type: "tool_call"; name: string; input: Record<string, unknown> }
  | { type: "tool_result"; name: string; is_error: boolean; summary: string }
  | { type: "decision"; purchase: AgentPurchase }
  | { type: "thinking"; text: string }
  | { type: "text"; text: string };

export interface AgentPurchase {
  decision_id: number;
  outcome: Outcome;
  reasons: string[];
  item: string;
  merchant: string;
  amount: number;
  category: string;
}
