import type {
  ApiErrorPayload,
  AuthConfigRead,
  HealthResponse,
  WorkspaceCreatePayload,
  WorkspaceRead,
  TargetCredentialStatusRead,
  TargetCredentialWritePayload,
  TokenResponse,
  User,
} from "../types/api";
import type {
  AuditOutcome,
  PaginatedAuditLogsResponse,
  PaginatedTargetsResponse,
  ScopeDecisionRead,
  ScopeEvaluationPayload,
  ScopePolicyCreatePayload,
  ScopePolicyRead,
  ScopePolicyReviewPayload,
  ScopePolicyUpdatePayload,
  TargetCreatePayload,
  TargetDetailRead,
  TargetRead,
  TargetStatus,
  TargetType,
  TargetUpdatePayload,
} from "../types/governance";
import type {
  AssessmentCancelPayload,
  AssessmentCreatePayload,
  AssessmentDetailRead,
  AssessmentRead,
  AssessmentReviewPayload,
  AssessmentSummaryRead,
  AssessmentType,
  AssessmentUpdatePayload,
  AssessmentStatus,
  EvidenceCreatePayload,
  FindingEvidenceRead,
  EvidenceUpdatePayload,
  FindingCreatePayload,
  FindingDetailRead,
  FindingRead,
  FindingSeverity,
  FindingStatus,
  FindingStatusPayload,
  FindingUpdatePayload,
  PaginatedAssessmentsResponse,
  PaginatedFindingsResponse,
  RiskSummaryRead,
} from "../types/phase3";
import type {
  AssessmentRunCreatePayload,
  AssessmentAdapterManifestRead,
  AssessmentRunCancellationPayload,
  AssessmentRunDetailRead,
  AssessmentRunRead,
  AssessmentRunStaleRecoveryPayload,
  AssessmentRunSubmitPayload,
  AssessmentRunStatus,
  RunApprovalPayload,
  RunDispatchPayload,
  PaginatedAssessmentRunsResponse,
  PaginatedRunEventsResponse,
  RunDispatchResponse,
} from "../types/runs";
import type {
  AuthorizationCreatePayload,
  AuthorizationRead,
  AuthorizationReviewPayload,
  AuthorizationRevokePayload,
  FindingImportBatchRead,
  FindingImportPayload,
  FindingScorePayload,
  FindingScoreRead,
  FindingSourceRead,
  GeminiAssessmentSummaryRead,
  IntelligenceRunRead,
  PaginatedReviewItemsRead,
  ReviewItemCreatePayload,
  ReviewItemDecisionPayload,
  ReviewItemRead,
} from "../types/phase4";
import type {
  AssessmentComparisonPayload,
  AssessmentComparisonRead,
  AssessmentSnapshotRead,
  DashboardFilters,
  DashboardSummaryRead,
  DashboardTrendsRead,
  PaginatedAssessmentHistory,
  PaginatedRecentAssessments,
  PaginatedRecentFindings,
  PaginatedReports,
  RemediationProgressRead,
  ReportCreatePayload,
  ReportRead,
  ReportFormat,
} from "../types/phase5";
import type {
  ApiOperationMethod,
  ApiOperationRead,
  AssetFixtureImportPayload,
  AssetImportBatchRead,
  DiscoveredAssetRead,
  InventoryAssetKind,
  OpenApiFixtureImportPayload,
  OpenApiImportBatchRead,
  PaginatedApiOperationsRead,
  PaginatedAssetsRead,
  PaginatedProtocolInventoryRead,
  ProtocolFixtureImportPayload,
  ProtocolInventoryImportRead,
  RestAssessmentRead,
  RestAssessmentFixturePayload,
} from "../types/syntheticInventory";
import type {
  SyntheticAssessmentProfile,
  SyntheticProfileApplyPayload,
  SyntheticProfileApplyRead,
  SyntheticProfileCatalogRead,
} from "../types/syntheticProfiles";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000/api/v1";

const TOKEN_STORAGE_KEY = "recontact_access_token";
const WORKSPACE_STORAGE_KEY = "recontact_active_workspace";

export function getActiveWorkspaceId(): string | null {
  if (typeof localStorage === "undefined") return null;
  return localStorage.getItem(WORKSPACE_STORAGE_KEY);
}

export function setActiveWorkspaceId(workspaceId: string | null): void {
  if (typeof localStorage === "undefined") return;
  if (workspaceId) {
    localStorage.setItem(WORKSPACE_STORAGE_KEY, workspaceId);
  } else {
    localStorage.removeItem(WORKSPACE_STORAGE_KEY);
  }
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details?: unknown;

  constructor(message: string, status: number, code = "api_error", details?: unknown) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getStoredToken(): string | null {
  if (typeof sessionStorage === "undefined") return null;
  return sessionStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof sessionStorage === "undefined") return;
  if (token) {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

function buildQuery(params: Record<string, string | number | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== null && val !== "") {
      search.set(key, String(val));
    }
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");

  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const workspaceId = getActiveWorkspaceId();
  if (workspaceId) {
    headers.set("X-Workspace-ID", workspaceId);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    let code = "http_error";
    let details: unknown;
    try {
      const data = (await response.json()) as ApiErrorPayload;
      if (data.error?.message) {
        message = data.error.message;
        code = data.error.code;
        details = data.error.details;
      }
    } catch {
      // Preserve fallback HTTP message if response is non-JSON.
    }
    throw new ApiClientError(message, response.status, code, details);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getHealth: () => request<HealthResponse>("/health"),
  getAuthConfig: () => request<AuthConfigRead>("/auth/config"),
  login: (email: string, password: string) =>
    request<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  registerDev: (email: string, full_name: string, password: string) =>
    request<User>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, full_name, password }),
    }),
  getMe: () => request<User>("/auth/me"),
  listUsers: () => request<User[]>("/users"),
  listWorkspaces: () => request<WorkspaceRead[]>("/workspaces"),
  createWorkspace: (payload: WorkspaceCreatePayload) =>
    request<WorkspaceRead>("/workspaces", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listWorkspaceMemberships: (workspaceId: string) =>
    request<Array<{
      id: string;
      workspace_id: string;
      user_id: string;
      role: "admin" | "analyst" | "viewer";
      status: "active" | "removed";
      is_active: boolean;
      created_at: string;
      updated_at: string;
    }>>(`/workspaces/${workspaceId}/memberships`),
  setWorkspaceMembership: (
    workspaceId: string,
    payload: { user_id: string; role: "admin" | "analyst" | "viewer" },
  ) =>
    request<Record<string, unknown>>(`/workspaces/${workspaceId}/memberships`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  removeWorkspaceMembership: (workspaceId: string, userId: string) =>
    request<void>(`/workspaces/${workspaceId}/memberships/${userId}`, {
      method: "DELETE",
    }),

  // Targets
  listTargets: (params: {
    status?: TargetStatus;
    target_type?: TargetType;
    search?: string;
    limit?: number;
    offset?: number;
  } = {}) => request<PaginatedTargetsResponse>(`/targets${buildQuery(params)}`),

  getTarget: (targetId: string) => request<TargetDetailRead>(`/targets/${targetId}`),

  getTargetCredentials: (targetId: string) =>
    request<TargetCredentialStatusRead>(`/targets/${targetId}/credentials`),
  setTargetCredentials: (targetId: string, payload: TargetCredentialWritePayload) =>
    request<TargetCredentialStatusRead>(`/targets/${targetId}/credentials`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deleteTargetCredentials: (targetId: string) =>
    request<void>(`/targets/${targetId}/credentials`, { method: "DELETE" }),

  createTarget: (payload: TargetCreatePayload) =>
    request<TargetRead>("/targets", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateTarget: (targetId: string, payload: TargetUpdatePayload) =>
    request<TargetRead>(`/targets/${targetId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  activateTarget: (targetId: string, note?: string) =>
    request<TargetRead>(`/targets/${targetId}/activate`, {
      method: "POST",
      body: JSON.stringify(note ? { note } : {}),
    }),

  deactivateTarget: (targetId: string, note?: string) =>
    request<TargetRead>(`/targets/${targetId}/deactivate`, {
      method: "POST",
      body: JSON.stringify(note ? { note } : {}),
    }),

  archiveTarget: (targetId: string, note?: string) =>
    request<TargetRead>(`/targets/${targetId}/archive`, {
      method: "POST",
      body: JSON.stringify(note ? { note } : {}),
    }),

  // Scope Policies
  listScopePolicies: (targetId: string) =>
    request<ScopePolicyRead[]>(`/targets/${targetId}/scope-policies`),

  createScopePolicy: (targetId: string, payload: ScopePolicyCreatePayload) =>
    request<ScopePolicyRead>(`/targets/${targetId}/scope-policies`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateScopePolicy: (policyId: string, payload: ScopePolicyUpdatePayload) =>
    request<ScopePolicyRead>(`/scope-policies/${policyId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  reviewScopePolicy: (policyId: string, payload: ScopePolicyReviewPayload) =>
    request<ScopePolicyRead>(`/scope-policies/${policyId}/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  revokeScopePolicy: (policyId: string, reason: string) =>
    request<ScopePolicyRead>(`/scope-policies/${policyId}/revoke`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  disableScopePolicy: (policyId: string, reason?: string) =>
    request<ScopePolicyRead>(`/scope-policies/${policyId}/disable`, {
      method: "POST",
      body: JSON.stringify(reason ? { reason } : {}),
    }),

  // Scope Governance Simulation (Zero Network I/O)
  evaluateSimulatedScope: (targetId: string, payload: ScopeEvaluationPayload) =>
    request<ScopeDecisionRead>(`/targets/${targetId}/scope-evaluate`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Audit Logs (Read-Only)
  listAuditLogs: (params: {
    event_type?: string;
    resource_type?: string;
    outcome?: AuditOutcome;
    actor_id?: string;
    limit?: number;
    offset?: number;
  } = {}) => request<PaginatedAuditLogsResponse>(`/audit-logs${buildQuery(params)}`),

  // Assessments (record management only)
  listAssessments: (params: {
    target_id?: string;
    status?: AssessmentStatus;
    assessment_type?: AssessmentType;
    search?: string;
    limit?: number;
    offset?: number;
  } = {}) => request<PaginatedAssessmentsResponse>(`/assessments${buildQuery(params)}`),

  getAssessment: (assessmentId: string) =>
    request<AssessmentDetailRead>(`/assessments/${assessmentId}`),

  createAssessment: (payload: AssessmentCreatePayload) =>
    request<AssessmentRead>("/assessments", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateAssessment: (assessmentId: string, payload: AssessmentUpdatePayload) =>
    request<AssessmentRead>(`/assessments/${assessmentId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  submitAssessment: (assessmentId: string) =>
    request<AssessmentRead>(`/assessments/${assessmentId}/submit`, { method: "POST" }),

  reviewAssessment: (assessmentId: string, payload: AssessmentReviewPayload) =>
    request<AssessmentRead>(`/assessments/${assessmentId}/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  startAssessment: (assessmentId: string) =>
    request<AssessmentRead>(`/assessments/${assessmentId}/start`, { method: "POST" }),

  completeAssessment: (assessmentId: string) =>
    request<AssessmentRead>(`/assessments/${assessmentId}/complete`, { method: "POST" }),

  cancelAssessment: (assessmentId: string, payload: AssessmentCancelPayload = {}) =>
    request<AssessmentRead>(`/assessments/${assessmentId}/cancel`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getAssessmentSummary: (assessmentId: string) =>
    request<AssessmentSummaryRead>(`/assessments/${assessmentId}/summary`),

  // Built-in, data-only synthetic assessment profiles
  listSyntheticProfiles: () =>
    request<SyntheticProfileCatalogRead>("/synthetic-profiles"),
  getSyntheticProfile: (profileId: string) =>
    request<SyntheticAssessmentProfile>(`/synthetic-profiles/${profileId}`),
  applySyntheticProfile: (assessmentId: string, payload: SyntheticProfileApplyPayload) =>
    request<SyntheticProfileApplyRead>(
      `/assessments/${assessmentId}/synthetic-profiles/apply`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    ),

  // Assessment run governance and dispatch status (read-only P1 surface)
  listAssessmentRuns: (params: {
    assessment_id?: string;
    target_id?: string;
    status?: AssessmentRunStatus;
    limit?: number;
    offset?: number;
  } = {}) => request<PaginatedAssessmentRunsResponse>(`/runs${buildQuery(params)}`),

  getAssessmentRun: (runId: string) =>
    request<AssessmentRunDetailRead>(`/runs/${runId}`),
  createAssessmentRun: (assessmentId: string, payload: AssessmentRunCreatePayload) =>
    request<AssessmentRunRead>(`/assessments/${assessmentId}/runs`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listAssessmentAdapters: () =>
    request<AssessmentAdapterManifestRead[]>("/assessment-adapters"),
  submitAssessmentRun: (runId: string, payload: AssessmentRunSubmitPayload = {}) =>
    request<AssessmentRunRead>(`/runs/${runId}/submit`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  cancelAssessmentRun: (runId: string, payload: AssessmentRunCancellationPayload) =>
    request<AssessmentRunRead>(`/runs/${runId}/cancel`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  recoverStaleAssessmentRun: (runId: string, payload: AssessmentRunStaleRecoveryPayload) =>
    request<AssessmentRunRead>(`/runs/${runId}/recover-stale`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  pauseAssessmentRun: (runId: string, payload: { expected_revision: number; expected_updated_at?: string }) =>
    request<AssessmentRunRead>(`/runs/${runId}/pause`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resumeAssessmentRun: (runId: string, payload: { expected_revision: number; expected_updated_at?: string }) =>
    request<AssessmentRunRead>(`/runs/${runId}/resume`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  approveAssessmentRun: (runId: string, payload: RunApprovalPayload) =>
    request<AssessmentRunRead>(`/runs/${runId}/approve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  rejectAssessmentRun: (runId: string, payload: RunApprovalPayload) =>
    request<AssessmentRunRead>(`/runs/${runId}/reject`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  dispatchAssessmentRun: (runId: string, payload: RunDispatchPayload) =>
    request<RunDispatchResponse>(`/runs/${runId}/dispatch`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listAssessmentRunEvents: (runId: string, params: { limit?: number; offset?: number } = {}) =>
    request<PaginatedRunEventsResponse>(`/runs/${runId}/events${buildQuery(params)}`),

  getRunDispatchStatus: (runId: string) =>
    request<RunDispatchResponse>(`/runs/${runId}/dispatch`),

  // Synthetic findings, evidence metadata, and database-aggregated risk summary
  listFindings: (params: {
    assessment_id?: string;
    target_id?: string;
    severity?: FindingSeverity;
    status?: FindingStatus;
    category?: string;
    search?: string;
    limit?: number;
    offset?: number;
  } = {}) => request<PaginatedFindingsResponse>(`/findings${buildQuery(params)}`),

  createFinding: (assessmentId: string, payload: FindingCreatePayload) =>
    request<FindingRead>(`/assessments/${assessmentId}/findings`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getFinding: (findingId: string) =>
    request<FindingDetailRead>(`/findings/${findingId}`),

  updateFinding: (findingId: string, payload: FindingUpdatePayload) =>
    request<FindingRead>(`/findings/${findingId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  updateFindingStatus: (findingId: string, payload: FindingStatusPayload) =>
    request<FindingRead>(`/findings/${findingId}/status`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createFindingEvidence: (findingId: string, payload: EvidenceCreatePayload) =>
    request<FindingEvidenceRead>(`/findings/${findingId}/evidence`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateFindingEvidence: (
    evidenceId: string,
    payload: EvidenceUpdatePayload,
  ) =>
    request<FindingEvidenceRead>(`/evidence/${evidenceId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteFindingEvidence: (evidenceId: string) =>
    request<void>(`/evidence/${evidenceId}`, { method: "DELETE" }),

  getRiskSummary: (params: { target_id?: string; assessment_id?: string } = {}) =>
    request<RiskSummaryRead>(`/risk-summary${buildQuery(params)}`),

  // Phase 4: authorization and record-only security intelligence
  listAssessmentAuthorizations: (assessmentId: string) =>
    request<AuthorizationRead[]>(`/assessments/${assessmentId}/authorizations`),

  createAssessmentAuthorization: (
    assessmentId: string,
    payload: AuthorizationCreatePayload,
  ) =>
    request<AuthorizationRead>(`/assessments/${assessmentId}/authorizations`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  reviewAuthorization: (authorizationId: string, payload: AuthorizationReviewPayload) =>
    request<AuthorizationRead>(`/authorizations/${authorizationId}/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  revokeAuthorization: (authorizationId: string, payload: AuthorizationRevokePayload) =>
    request<AuthorizationRead>(`/authorizations/${authorizationId}/revoke`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createFindingImportBatch: (payload: FindingImportPayload) =>
    request<FindingImportBatchRead>("/finding-import-batches", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getFindingImportBatch: (batchId: string) =>
    request<FindingImportBatchRead>(`/finding-import-batches/${batchId}`),

  getFindingSources: (findingId: string) =>
    request<FindingSourceRead[]>(`/findings/${findingId}/sources`),

  getFindingScores: (findingId: string) =>
    request<FindingScoreRead[]>(`/findings/${findingId}/scores`),

  createFindingScore: (findingId: string, payload: FindingScorePayload) =>
    request<FindingScoreRead>(`/findings/${findingId}/scores`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listFindingIntelligenceRuns: (findingId: string) =>
    request<IntelligenceRunRead[]>(`/findings/${findingId}/intelligence-runs`),

  createFindingIntelligenceRun: (findingId: string) =>
    request<IntelligenceRunRead>(`/findings/${findingId}/intelligence-runs`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  createGeminiFindingAssistance: (findingId: string) =>
    request<IntelligenceRunRead>(`/findings/${findingId}/gemini-assistance`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  createGeminiAssessmentSummary: (assessmentId: string) =>
    request<GeminiAssessmentSummaryRead>(`/assessments/${assessmentId}/gemini-summary`, {
      method: "POST",
      body: JSON.stringify({}),
    }),

  getIntelligenceRun: (runId: string) =>
    request<IntelligenceRunRead>(`/intelligence-runs/${runId}`),

  createFindingReviewItem: (findingId: string, payload: ReviewItemCreatePayload) =>
    request<ReviewItemRead>(`/findings/${findingId}/review-items`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listReviewItems: (params: { status?: string; limit?: number; offset?: number } = {}) =>
    request<PaginatedReviewItemsRead>(`/review-items${buildQuery(params)}`),

  getReviewItem: (itemId: string) =>
    request<ReviewItemRead>(`/review-items/${itemId}`),

  decideReviewItem: (itemId: string, payload: ReviewItemDecisionPayload) =>
    request<ReviewItemRead>(`/review-items/${itemId}/decision`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Synthetic inventory; fixture documents are supplied in the request body and never fetched.
  listAssets: (
    targetId: string,
    params: {
      asset_kind?: InventoryAssetKind;
      search?: string;
      limit?: number;
      offset?: number;
    } = {},
  ) => request<PaginatedAssetsRead>(`/targets/${targetId}/assets${buildQuery(params)}`),
  getAsset: (targetId: string, assetId: string) =>
    request<DiscoveredAssetRead>(`/targets/${targetId}/assets/${assetId}`),
  importAssetFixture: (targetId: string, payload: AssetFixtureImportPayload) =>
    request<AssetImportBatchRead>(`/targets/${targetId}/asset-imports`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAssetImportBatch: (batchId: string) =>
    request<AssetImportBatchRead>(`/asset-import-batches/${batchId}`),
  importOpenApiFixture: (assetId: string, payload: OpenApiFixtureImportPayload) =>
    request<OpenApiImportBatchRead>(`/assets/${assetId}/openapi-imports`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getOpenApiImportBatch: (batchId: string) =>
    request<OpenApiImportBatchRead>(`/openapi-import-batches/${batchId}`),
  listAssetApiOperations: (
    targetId: string,
    assetId: string,
    params: { method?: ApiOperationMethod; limit?: number; offset?: number } = {},
  ) =>
    request<PaginatedApiOperationsRead>(
      `/targets/${targetId}/assets/${assetId}/api-operations${buildQuery(params)}`,
    ),
  getApiOperation: (operationId: string) =>
    request<ApiOperationRead>(`/api-operations/${operationId}`),
  runRestFixtureAssessment: (payload: {
    document_format: "json" | "yaml";
    openapi_document: string;
    fixture: RestAssessmentFixturePayload;
    assessment_id?: string | null;
  }) =>
    request<RestAssessmentRead>("/rest-api-assessment/fixture", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  importProtocolFixture: (assetId: string, payload: ProtocolFixtureImportPayload) =>
    request<ProtocolInventoryImportRead>(`/assets/${assetId}/protocol-fixture-imports`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listProtocolInventory: (targetId: string, assetId: string, params: { limit?: number; offset?: number } = {}) =>
    request<PaginatedProtocolInventoryRead>(
      `/targets/${targetId}/assets/${assetId}/protocol-inventory-imports${buildQuery(params)}`,
    ),

  // Phase 5: dashboard, history, comparison, and reports
  getDashboardSummary: (params: DashboardFilters = {}) =>
    request<DashboardSummaryRead>(`/dashboard/summary${buildQuery({ ...params })}`),
  getDashboardTrends: (params: { granularity?: "day" | "week" | "month"; date_from?: string; date_to?: string } = {}) =>
    request<DashboardTrendsRead>(`/dashboard/trends${buildQuery(params)}`),
  getRecentAssessments: (params: { limit?: number; offset?: number } = {}) =>
    request<PaginatedRecentAssessments>(`/dashboard/recent-assessments${buildQuery(params)}`),
  getRecentFindings: (params: { limit?: number; offset?: number } = {}) =>
    request<PaginatedRecentFindings>(`/dashboard/recent-findings${buildQuery(params)}`),
  getRemediationProgress: () =>
    request<RemediationProgressRead>("/dashboard/remediation-progress"),
  listAssessmentHistory: (params: { status?: string; target_id?: string; search?: string; limit?: number; offset?: number } = {}) =>
    request<PaginatedAssessmentHistory>(`/assessments/history${buildQuery(params)}`),
  getAssessmentHistory: (assessmentId: string) =>
    request<Record<string, unknown>>(`/assessments/${assessmentId}/history`),
  listAssessmentSnapshots: (assessmentId: string) =>
    request<AssessmentSnapshotRead[]>(`/assessments/${assessmentId}/snapshots`),
  getAssessmentSnapshot: (snapshotId: string) =>
    request<AssessmentSnapshotRead>(`/assessment-snapshots/${snapshotId}`),
  compareAssessments: (payload: AssessmentComparisonPayload) =>
    request<AssessmentComparisonRead>("/assessments/compare", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAssessmentComparison: (comparisonId: string) =>
    request<AssessmentComparisonRead>(`/assessment-comparisons/${comparisonId}`),
  createAssessmentReport: (assessmentId: string, payload: ReportCreatePayload) =>
    request<ReportRead>(`/assessments/${assessmentId}/reports`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listReports: (params: { limit?: number; offset?: number } = {}) =>
    request<PaginatedReports>(`/reports${buildQuery(params)}`),
  getReport: (reportId: string) =>
    request<ReportRead>(`/reports/${reportId}`),
  downloadReport: async (reportId: string, format: ReportFormat): Promise<Blob> => {
    const token = getStoredToken();
    const headers = new Headers({ Accept: "*/*" });
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const workspaceId = getActiveWorkspaceId();
    if (workspaceId) headers.set("X-Workspace-ID", workspaceId);
    const response = await fetch(`${API_BASE_URL}/reports/${reportId}/content/${format}`, { headers });
    if (!response.ok) throw new ApiClientError(
      response.status === 410 ? "Report artifact has expired." : "Unable to download report.",
      response.status,
      response.status === 410 ? "report_expired" : "http_error",
    );
    return response.blob();
  },
  retireReport: (reportId: string) =>
    request<void>(`/reports/${reportId}`, { method: "DELETE" }),
};
