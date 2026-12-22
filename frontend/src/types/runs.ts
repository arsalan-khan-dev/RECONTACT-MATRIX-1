export type AssessmentRunStatus =
  | "draft"
  | "pending_approval"
  | "approved"
  | "queued"
  | "dispatching"
  | "running"
  | "pause_requested"
  | "paused"
  | "resume_requested"
  | "cancelling"
  | "cancelled"
  | "completed"
  | "failed"
  | "expired"
  | "rejected";

export type RunDispatchStatus = "pending" | "retry_wait" | "delivered" | "blocked" | "failed";
export type RunDispatchAttemptStatus =
  | "pending"
  | "retry_scheduled"
  | "delivered"
  | "blocked"
  | "failed";

export interface AssessmentRunRead {
  id: string;
  assessment_id: string;
  assessment_name: string | null;
  target_id: string | null;
  run_number: number;
  status: AssessmentRunStatus;
  revision: number;
  created_by: string;
  submitted_by: string;
  approved_by: string | null;
  approved_at: string | null;
  scope_policy_id: string;
  scope_policy_version: number;
  authorization_id: string | null;
  execution_mode:
    | "synthetic"
    | "controlled_local"
    | "authorized_architecture"
    | "authorized_config"
    | "authorized_live";
  target_hostname?: string | null;
  adapter_id: string;
  local_fixture_id: string | null;
  selected_modules?: string[] | null;
  profile_id: string;
  profile_version: string;
  synthetic_fixture_id: string;
  plan_hash: string;
  correlation_id: string;
  idempotency_key: string;
  current_attempt: number;
  requested_at: string;
  queued_at: string | null;
  started_at: string | null;
  paused_at: string | null;
  cancelling_at: string | null;
  cancelled_at: string | null;
  completed_at: string | null;
  deadline_at: string | null;
  cancel_reason: string | null;
  failure_code: string | null;
  result_summary?: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface RunApprovalRead {
  id: string;
  run_id: string;
  decision_number: number;
  decision: "pending" | "approved" | "rejected" | "revoked";
  submitted_by: string;
  reviewer_id: string | null;
  rationale: string;
  plan_hash: string;
  scope_policy_id: string;
  scope_policy_version: number;
  authorization_id: string | null;
  execution_mode: "synthetic" | "controlled_local" | "authorized_architecture" | "authorized_config" | "authorized_live";
  adapter_id: string;
  profile_id: string;
  profile_version: string;
  valid_until: string;
  created_at: string;
  reviewed_at: string;
}

export interface AssessmentRunDetailRead extends AssessmentRunRead {
  assessment_name: string;
  target_name: string;
  target_id: string;
  latest_approval: RunApprovalRead | null;
}

export interface AssessmentRunCreatePayload {
  execution_mode?:
    | "synthetic"
    | "controlled_local"
    | "authorized_architecture"
    | "authorized_config"
    | "authorized_live";
  local_fixture_id?: string;
  selected_modules?: string[] | null;
  profile_id?: string;
  profile_version?: string;
  synthetic_fixture_id?: string;
  fixture_id?: string;
  idempotency_key?: string;
  expected_assessment_revision?: number | string;
}

export interface AssessmentRunSubmitPayload {
  rationale?: string;
  expected_revision?: number;
  expected_updated_at?: string;
}

export interface AssessmentRunCancellationPayload {
  reason: string;
}

export interface AssessmentRunStaleRecoveryPayload {
  reason: string;
}

export interface RunApprovalPayload {
  decision: "approve" | "reject";
  rationale: string;
  plan_hash?: string;
  expected_revision?: number;
  expected_updated_at?: string;
}

export interface RunDispatchPayload {
  idempotency_key: string;
  expected_revision: number;
  plan_hash: string;
}

export interface AssessmentRunControlPayload {
  expected_revision: number;
  expected_updated_at?: string;
}

export interface PaginatedAssessmentRunsResponse {
  items: AssessmentRunRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface AssessmentRunEventRead {
  id: string;
  run_id: string;
  sequence_no: number;
  event_type: string;
  previous_status: AssessmentRunStatus | null;
  new_status: AssessmentRunStatus;
  actor_id: string | null;
  correlation_id: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface PaginatedRunEventsResponse {
  items: AssessmentRunEventRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface RunDispatchAttemptRead {
  id: string;
  outbox_id: string;
  attempt_number: number;
  request_type: "initial" | "retry";
  idempotency_key: string;
  status: RunDispatchAttemptStatus;
  requested_by: string;
  correlation_id: string;
  request_correlation_id: string;
  reason: string | null;
  failure_code: string | null;
  retry_of_attempt_id: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface RunDispatchStatusRead {
  id: string;
  run_id: string;
  task_name: "worker.health" | "synthetic.run" | "controlled_local.run" | "authorized_config.run";
  plan_hash: string;
  status: RunDispatchStatus;
  attempt_count: number;
  available_at: string;
  correlation_id: string;
  request_correlation_id: string;
  requested_by: string;
  last_error_code: string | null;
  delivered_at: string | null;
  created_at: string;
  updated_at: string;
  attempts: RunDispatchAttemptRead[];
}

export interface AssessmentAdapterManifestRead {
  adapter_id: string;
  execution_mode: string;
  display_name: string;
  enabled: boolean;
  network_boundary: string;
  capabilities: string[];
  limitations: string[];
}

export interface RunDispatchResponse {
  run_id: string;
  run_status: AssessmentRunStatus;
  run_revision: number;
  dispatch: RunDispatchStatusRead;
}
