import type {
  AssessmentRunCreatePayload as BaseAssessmentRunCreatePayload,
  AssessmentRunRead as BaseAssessmentRunRead,
} from "./runs";

export type TargetType = "web" | "api" | "hybrid";
export type TargetStatus = "draft" | "active" | "inactive" | "archived";

export type ScanIntensity = "conservative" | "standard";
export type ScopeAuthorizationStatus = "pending_review" | "approved" | "revoked" | "expired";
export type ScopePolicyStatus = "draft" | "active" | "disabled";

export type AuditOutcome = "success" | "denied" | "failure";

export type ExecutionMode =
  | "synthetic"
  | "controlled_local"
  | "authorized_architecture"
  | "authorized_config"
  | "authorized_live";

export interface UniversalAssessmentModule {
  id: string;
  label: string;
  description: string;
  provenance: string;
}

export const UNIVERSAL_ASSESSMENT_MODULES: readonly UniversalAssessmentModule[] = [
  {
    id: "http_security_headers",
    label: "HTTP Security Headers",
    description: "Inspects HSTS, CSP, X-Frame-Options, X-Content-Type-Options, and Referrer-Policy headers.",
    provenance: "live_http_observation",
  },
  {
    id: "tls_configuration",
    label: "TLS Configuration",
    description: "Verifies HTTPS transport posture, certificate validity metadata, and redirect behavior.",
    provenance: "live_http_observation",
  },
  {
    id: "cors_configuration",
    label: "CORS Configuration",
    description: "Checks Access-Control-Allow-* headers on safe read-only GET/OPTIONS responses.",
    provenance: "live_http_observation",
  },
  {
    id: "openapi_discovery",
    label: "OpenAPI Discovery",
    description: "Checks standard OpenAPI/Swagger specification paths within the approved scope.",
    provenance: "live_http_observation",
  },
  {
    id: "api_auth_metadata",
    label: "API Auth Metadata",
    description: "Observes WWW-Authenticate and unauthenticated response metadata without credential stuffing.",
    provenance: "live_http_observation",
  },
  {
    id: "api_response_configuration",
    label: "API Response Configuration",
    description: "Evaluates content-type, cache-control, and server disclosure headers on API responses.",
    provenance: "live_http_observation",
  },
  {
    id: "rate_limit_observation",
    label: "Rate Limit Observation",
    description: "Records Retry-After and X-RateLimit-* headers within the pinned requests-per-second cap.",
    provenance: "live_http_observation",
  },
  {
    id: "safe_endpoint_discovery",
    label: "Safe Endpoint Discovery",
    description: "Performs bounded read-only checks on explicitly allowlisted paths and robots/well-known metadata.",
    provenance: "live_http_observation",
  },
] as const;

export interface AssessmentRunCreatePayload
  extends Omit<BaseAssessmentRunCreatePayload, "execution_mode"> {
  execution_mode?: ExecutionMode;
  selected_modules?: string[] | null;
}

export interface AssessmentRunRead extends Omit<BaseAssessmentRunRead, "execution_mode"> {
  execution_mode: ExecutionMode;
  selected_modules?: string[] | null;
}

export interface ScopePolicySummary {
  id: string;
  version: number;
  authorization_status: ScopeAuthorizationStatus;
  policy_status: ScopePolicyStatus;
  expires_at: string;
  max_requests_per_sec: number;
  scan_intensity: ScanIntensity;
  allowed_hostnames?: string[];
  allowed_path_prefixes?: string[];
  excluded_paths?: string[];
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
