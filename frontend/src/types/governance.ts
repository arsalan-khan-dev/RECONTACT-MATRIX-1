export type TargetType = "web" | "api" | "hybrid";
export type TargetStatus = "draft" | "active" | "inactive" | "archived";

export type ScanIntensity = "conservative" | "standard";
export type ScopeAuthorizationStatus = "pending_review" | "approved" | "revoked" | "expired";
export type ScopePolicyStatus = "draft" | "active" | "disabled";

export type AuditOutcome = "success" | "denied" | "failure";

export interface ScopePolicySummary {
  id: string;
  version: number;
  authorization_status: ScopeAuthorizationStatus;
  policy_status: ScopePolicyStatus;
  expires_at: string;
  max_requests_per_sec: number;
  scan_intensity: ScanIntensity;
}

export interface ScopePolicyRead extends ScopePolicySummary {
  target_id: string;
  allowed_lab_identifiers: string[];
  allowed_hostnames: string[];
  allowed_path_prefixes: string[];
  excluded_paths: string[];
  created_by: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_note: string | null;
  revoked_by: string | null;
  revoked_at: string | null;
  revocation_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface TargetRead {
  id: string;
  name: string;
  description: string | null;
  target_type: TargetType;
  base_url: string;
  lab_reference: string;
  authorization_reference: string;
  authorization_confirmed: boolean;
  status: TargetStatus;
  created_by: string;
  updated_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface TargetDetailRead extends TargetRead {
  active_scope_policy: ScopePolicySummary | null;
}

export interface PaginatedTargetsResponse {
  items: TargetRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface TargetCreatePayload {
  name: string;
  description?: string | null;
  target_type: TargetType;
  base_url: string;
  lab_reference: string;
  authorization_reference: string;
  authorization_confirmed: boolean;
}

export type TargetUpdatePayload = Partial<TargetCreatePayload>;

export interface ScopePolicyCreatePayload {
  allowed_lab_identifiers: string[];
  allowed_hostnames: string[];
  allowed_path_prefixes: string[];
  excluded_paths: string[];
  max_requests_per_sec: number;
  scan_intensity: ScanIntensity;
  expires_at: string;
}

export type ScopePolicyUpdatePayload = Partial<ScopePolicyCreatePayload>;

export interface ScopePolicyReviewPayload {
  decision: "approve" | "reject";
  activate: boolean;
  review_note: string;
  expected_updated_at?: string;
}

export interface ScopeEvaluationPayload {
  simulated_url: string;
  simulated_method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE" | "HEAD" | "OPTIONS";
  simulated_lab_identifier?: string | null;
  simulated_policy_status?: ScopePolicyStatus | null;
  simulated_authorization_status?: ScopeAuthorizationStatus | null;
  source_module?: string;
}

export interface ScopeDecisionRead {
  is_simulation: true;
  allowed: boolean;
  reason_code: string;
  message: string;
  target_id: string;
  policy_id: string | null;
  policy_version: number | null;
  matched_rule: string | null;
  normalized_host: string | null;
  normalized_path: string | null;
  evaluated_at: string;
}

export interface AuditLogRead {
  id: string;
  actor_id: string | null;
  actor_email: string | null;
  event_type: string;
  resource_type: string;
  resource_id: string | null;
  action: string;
  outcome: AuditOutcome;
  correlation_id: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface PaginatedAuditLogsResponse {
  items: AuditLogRead[];
  total: number;
  limit: number;
  offset: number;
}
