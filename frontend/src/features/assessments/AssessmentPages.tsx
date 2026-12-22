import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ClipboardCheck, Pencil, Plus, ShieldCheck } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { DataTable, type TableColumn } from "../../components/ui/DataTable";
import { FormField, Input } from "../../components/ui/FormField";
import { Pagination } from "../../components/ui/Pagination";
import { PermissionDenied } from "../../components/ui/PermissionDenied";
import { Select } from "../../components/ui/Select";
import { ErrorState } from "../../components/ui/States";
import { ApiClientError, apiClient } from "../../lib/apiClient";
import { assessmentStatusTone } from "../../lib/statusBadges";
import { useAuth } from "../auth/AuthContext";
import { AssessmentFormModal } from "./AssessmentFormModal";
import { AuthorizationRecordsPanel } from "./AuthorizationRecordsPanel";
import { SyntheticProfilesPanel } from "./SyntheticProfilesPanel";
import {
  UNIVERSAL_ASSESSMENT_MODULES,
  type ExecutionMode,
  type TargetRead,
} from "../../types/governance";
import type {
  AssessmentCreatePayload,
  AssessmentRead,
  AssessmentStatus,
  AssessmentType,
  AssessmentUpdatePayload,
} from "../../types/phase3";

const PAGE_SIZE = 10;
const NO_TARGETS: TargetRead[] = [];

function isForbidden(error: unknown): boolean {
  return error instanceof ApiClientError && error.status === 403;
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

function timestamp(value: string | null): string {
  return value ? new Date(value).toLocaleString() : "—";
}

function LifecycleNotice() {
  return (
    <div className="flex items-start gap-2.5 rounded-lg border border-border bg-surface px-4 py-3 text-xs text-text-secondary">
      <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-brand" aria-hidden="true" />
      <span>
        Synthetic runs use data-only fixtures. Controlled-local runs make at most two read-only
        requests to the built-in internal fixture; no external target execution is enabled.
      </span>
    </div>
  );
}

function ReviewDialog({
  decision,
  busy,
  onClose,
  onSubmit,
}: {
  decision: "approve" | "reject" | null;
  busy: boolean;
  onClose: () => void;
  onSubmit: (decision: "approve" | "reject", note: string) => void;
}) {
  const [note, setNote] = useState("");
  useEffect(() => {
    if (decision) setNote("");
  }, [decision]);
  if (!decision) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="assessment-review-title"
    >
      <div className="w-full max-w-md space-y-4 rounded-lg border border-border bg-card p-5">
        <h2 id="assessment-review-title" className="text-sm font-semibold text-text-primary">
          {decision === "approve" ? "Approve assessment" : "Return assessment to draft"}
        </h2>
        <FormField id="assessment-review-note" label="Review rationale (minimum 10 characters)">
          <textarea
            id="assessment-review-note"
            minLength={10}
            maxLength={1000}
            required
            value={note}
            onChange={(event) => setNote(event.target.value)}
            className="min-h-24 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text-primary"
          />
        </FormField>
        {decision === "approve" && (
          <p className="text-xs text-text-secondary">
            Approval records the administrative decision for a governed synthetic or record-only
            assessment. It does not create a run, activate a worker, or authorize live target
            testing. External execution still requires separate approved authorization and scope
            validation.
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" size="sm" onClick={onClose}>
            Close
          </Button>
          <Button
            type="button"
            size="sm"
            loading={busy}
            disabled={note.trim().length < 10}
            onClick={() => onSubmit(decision, note.trim())}
          >
            {decision === "approve" ? "Approve" : "Reject"}
          </Button>
        </div>
      </div>
    </div>
  );
}

export function AssessmentsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canWrite = user?.role === "admin" || user?.role === "analyst";
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<AssessmentStatus | "">("");
  const [assessmentType, setAssessmentType] = useState<AssessmentType | "">("");
  const [targetId, setTargetId] = useState("");
  const [offset, setOffset] = useState(0);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<AssessmentRead | null>(null);
  const [actionError, setActionError] = useState<unknown>(null);

  const listQuery = useQuery({
    queryKey: ["assessments", { search, status, assessmentType, targetId, offset }],
    queryFn: () =>
      apiClient.listAssessments({
        search: search.trim() || undefined,
        status: status || undefined,
        assessment_type: assessmentType || undefined,
        target_id: targetId || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
  });
  const targetsQuery = useQuery({
    queryKey: ["assessment-target-options"],
    queryFn: () => apiClient.listTargets({ limit: 100 }),
  });
  const activeTargets = (targetsQuery.data?.items ?? []).filter((target) => target.status === "active");
  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["assessments"] });
  const createMutation = useMutation({
    mutationFn: (payload: AssessmentCreatePayload) => apiClient.createAssessment(payload),
    onSuccess: invalidate,
    onError: setActionError,
  });
  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: AssessmentUpdatePayload }) =>
      apiClient.updateAssessment(id, payload),
    onSuccess: invalidate,
    onError: setActionError,
  });

  const columns: TableColumn<AssessmentRead>[] = [
    {
      key: "name",
      header: "Assessment",
      render: (row) => (
        <Link className="font-medium text-brand hover:underline" to={`/assessments/${row.id}`}>
          {row.name}
        </Link>
      ),
    },
    { key: "type", header: "Type", render: (row) => <Badge>{row.assessment_type}</Badge> },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <Badge tone={assessmentStatusTone(row.status)} className="uppercase">
          {row.status.replace("_", " ")}
        </Badge>
      ),
    },
    {
      key: "created",
      header: "Created",
      render: (row) => (
        <span className="font-mono text-xs text-text-secondary">{timestamp(row.created_at)}</span>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (row) => (
        <div className="flex items-center gap-2">
          <Link to={`/assessments/${row.id}`} className="text-xs text-brand hover:underline">
            Details
          </Link>
          {canWrite && row.status === "draft" && (
            <Button
              variant="ghost"
              size="sm"
              aria-label={`Edit ${row.name}`}
              onClick={() => {
                setEditing(row);
                setFormOpen(true);
              }}
            >
              <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
          )}
        </div>
      ),
    },
  ];

  if (isForbidden(listQuery.error)) {
    return <PermissionDenied message="Your role cannot view assessment records." />;
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-text-primary">Assessments</h1>
          <p className="text-xs text-text-secondary">Governance records and approval lifecycle.</p>
        </div>
        {canWrite ? (
          <Button
            size="sm"
            onClick={() => {
              setEditing(null);
              setFormOpen(true);
            }}
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            Create Assessment
          </Button>
        ) : (
          <Badge>Read-Only (Viewer)</Badge>
        )}
      </div>
      <LifecycleNotice />
      {actionError ? (
        (isForbidden(actionError) ? (
          <PermissionDenied message="Your role is not permitted to perform this assessment action." />
        ) : (
          <ErrorState title="Assessment Action Failed" message={errorText(actionError, "Request failed.")} />
        ))
      ) : null}
      <Card>
        <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Input
            aria-label="Search assessments"
            placeholder="Search assessments..."
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setOffset(0);
            }}
          />
          <Select
            aria-label="Filter assessments by status"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as AssessmentStatus | "");
              setOffset(0);
            }}
          >
            <option value="">All statuses</option>
            {["draft", "pending_approval", "approved", "in_progress", "completed", "cancelled"].map(
              (value) => <option key={value} value={value}>{value.replace("_", " ")}</option>,
            )}
          </Select>
          <Select
            aria-label="Filter assessments by type"
            value={assessmentType}
            onChange={(event) => {
              setAssessmentType(event.target.value as AssessmentType | "");
              setOffset(0);
            }}
          >
            <option value="">All types</option>
            <option value="web">Web</option>
            <option value="api">API</option>
            <option value="hybrid">Hybrid</option>
          </Select>
          <Select
            aria-label="Filter assessments by target"
            value={targetId}
            onChange={(event) => {
              setTargetId(event.target.value);
              setOffset(0);
            }}
          >
            <option value="">All targets</option>
            {(targetsQuery.data?.items ?? []).map((target) => (
              <option key={target.id} value={target.id}>{target.name}</option>
            ))}
          </Select>
        </CardContent>
      </Card>
      <div className="rounded-lg border border-border bg-card">
        <DataTable
          columns={columns}
          rows={listQuery.data?.items ?? []}
          rowKey={(row) => row.id}
          isLoading={listQuery.isLoading}
          error={listQuery.isError ? errorText(listQuery.error, "Unable to load assessments.") : null}
          onRetry={() => listQuery.refetch()}
          emptyTitle="No assessments found"
          emptyDescription="Adjust filters or create a draft governance record."
        />
        {listQuery.data && (
          <Pagination
            total={listQuery.data.total}
            limit={listQuery.data.limit}
            offset={listQuery.data.offset}
            onPageChange={setOffset}
          />
        )}
      </div>
      <AssessmentFormModal
        open={formOpen}
        initialAssessment={editing}
        targets={activeTargets.length ? activeTargets : NO_TARGETS}
        onClose={() => {
          setFormOpen(false);
          setEditing(null);
        }}
        onSubmit={async (payload, assessmentId) => {
          setActionError(null);
          if (assessmentId) {
            await updateMutation.mutateAsync({
              id: assessmentId,
              payload: payload as AssessmentUpdatePayload,
            });
          } else {
            await createMutation.mutateAsync(payload as AssessmentCreatePayload);
          }
        }}
      />
    </div>
  );
}

export function AssessmentDetailPage() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const canWrite = user?.role === "admin" || user?.role === "analyst";
  const isAdmin = user?.role === "admin";
  const [reviewDecision, setReviewDecision] = useState<"approve" | "reject" | null>(null);
  const [executionMode, setExecutionMode] = useState<ExecutionMode>("synthetic");
  const [selectedModules, setSelectedModules] = useState<string[]>(() =>
    UNIVERSAL_ASSESSMENT_MODULES.map((m) => m.id),
  );
  const [editOpen, setEditOpen] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [runError, setRunError] = useState<unknown>(null);

  const detailQuery = useQuery({
    queryKey: ["assessment", id],
    queryFn: () => apiClient.getAssessment(id),
    enabled: Boolean(id),
  });
  const adapterCatalogQuery = useQuery({
    queryKey: ["assessment-adapters"],
    queryFn: () => apiClient.listAssessmentAdapters(),
    enabled: canWrite && ["approved", "in_progress"].includes(detailQuery.data?.status ?? ""),
  });
  const authorizedConfigAdapter = adapterCatalogQuery.data?.find(
    (adapter) =>
      adapter.adapter_id === "authorized.https-config.v1" &&
      adapter.execution_mode === "authorized_config",
  );
  const authorizedConfigEnabled = authorizedConfigAdapter?.enabled === true;
  const authorizedLiveAdapter = adapterCatalogQuery.data?.find(
    (adapter) =>
      adapter.adapter_id === "authorized.live-http.v1" &&
      adapter.execution_mode === "authorized_live",
  );
  const authorizedLiveEnabled = authorizedLiveAdapter?.enabled === true;
  const targetDetailQuery = useQuery({
    queryKey: ["target", detailQuery.data?.target_id],
    queryFn: () => apiClient.getTarget(detailQuery.data?.target_id ?? ""),
    enabled: Boolean(detailQuery.data?.target_id) && executionMode === "authorized_live",
  });
  const scopePoliciesQuery = useQuery({
    queryKey: ["scope-policies", detailQuery.data?.target_id],
    queryFn: () => apiClient.listScopePolicies(detailQuery.data?.target_id ?? ""),
    enabled: Boolean(detailQuery.data?.target_id) && executionMode === "authorized_live",
  });
  const summaryQuery = useQuery({
    queryKey: ["assessment-summary", id],
    queryFn: () => apiClient.getAssessmentSummary(id),
    enabled: Boolean(id),
  });
  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["assessment", id] }),
      queryClient.invalidateQueries({ queryKey: ["assessment-summary", id] }),
      queryClient.invalidateQueries({ queryKey: ["assessments"] }),
    ]);
  };
  const lifecycleMutation = useMutation({
    mutationFn: (action: "submit" | "start" | "complete" | "cancel") => {
      if (action === "submit") return apiClient.submitAssessment(id);
      if (action === "start") return apiClient.startAssessment(id);
      if (action === "complete") return apiClient.completeAssessment(id);
      return apiClient.cancelAssessment(id);
    },
    onMutate: () => setActionError(null),
    onSuccess: refresh,
    onError: setActionError,
  });
  const createRunMutation = useMutation({
    mutationFn: () =>
      apiClient.createAssessmentRun(
        id,
        executionMode === "controlled_local"
          ? {
              execution_mode: executionMode,
              local_fixture_id: "controlled_web_api_v1",
            }
          : executionMode === "authorized_config"
            ? { execution_mode: "authorized_config" }
            : executionMode === "authorized_live"
              ? {
                  execution_mode: "authorized_live",
                  selected_modules: selectedModules,
                }
              : { execution_mode: executionMode, profile_id: "synthetic_only", profile_version: "1" },
      ),
    onMutate: () => setRunError(null),
    onSuccess: async (run) => {
      await refresh();
      navigate(`/runs/${run.id}`);
    },
    onError: setRunError,
  });
  const reviewMutation = useMutation({
    mutationFn: ({ decision, review_note }: { decision: "approve" | "reject"; review_note?: string }) =>
      apiClient.reviewAssessment(id, {
        decision,
        review_note: review_note ?? "",
        expected_updated_at: assessment?.updated_at,
      }),
    onMutate: () => setActionError(null),
    onSuccess: async () => {
      setReviewDecision(null);
      await refresh();
      await detailQuery.refetch();
    },
    onError: setActionError,
  });
  const editMutation = useMutation({
    mutationFn: (payload: AssessmentUpdatePayload) => apiClient.updateAssessment(id, payload),
    onMutate: () => setActionError(null),
    onSuccess: async () => {
      setEditOpen(false);
      await refresh();
    },
    onError: setActionError,
  });

  if (detailQuery.isLoading) {
    return <div role="status" className="py-10 text-center text-sm text-text-secondary">Loading assessment...</div>;
  }
  if (isForbidden(detailQuery.error)) {
    return <PermissionDenied message="Your role cannot view assessment details." />;
  }
  if (detailQuery.isError || !detailQuery.data) {
    return (
      <ErrorState
        title="Assessment Unavailable"
        message={errorText(detailQuery.error, "Assessment could not be loaded.")}
        onRetry={() => detailQuery.refetch()}
      />
    );
  }

  const assessment = detailQuery.data;
  const pinnedPolicyUsable =
    assessment.pinned_scope_policy.authorization_status === "approved" &&
    assessment.pinned_scope_policy.policy_status === "active" &&
    new Date(assessment.pinned_scope_policy.expires_at).getTime() > Date.now();
  const pinnedPolicyWarning = pinnedPolicyUsable
    ? null
    : "This assessment is pinned to a disabled, revoked, or expired scope policy. Its lifecycle and run planning are blocked. Preserve this assessment history and create a new assessment against the currently active approved policy; do not silently rebind it.";
  const actionErrorView = actionError ? (
    isForbidden(actionError) ? (
      <ErrorState
        title="Approval Blocked"
        message={errorText(actionError, "This user is not eligible to approve or reject the assessment.")}
      />
    ) : (
      <ErrorState title="Lifecycle Action Failed" message={errorText(actionError, "Request failed.")} />
    )
  ) : null;
  const canSubmit = canWrite && pinnedPolicyUsable && assessment.status === "draft";
  const makerCheckerBlocked =
    isAdmin &&
    assessment.status === "pending_approval" &&
    (assessment.created_by === user?.id || assessment.submitted_by === user?.id);
  const runErrorView = runError ? (
    isForbidden(runError) ? (
      <PermissionDenied message="Your role is not permitted to create assessment runs." />
    ) : (
      <ErrorState title="Run Creation Failed" message={errorText(runError, "Run creation failed.")} />
    )
  ) : null;
  const canReview =
    isAdmin &&
    assessment.status === "pending_approval" &&
    !makerCheckerBlocked;
  const canApprove = canReview && pinnedPolicyUsable;
  const canReject = canReview;
  const canStart = canWrite && pinnedPolicyUsable && assessment.status === "approved";
  const canComplete = canWrite && assessment.status === "in_progress";
  const canCancel = canWrite && !["completed", "cancelled"].includes(assessment.status);

  return (
    <div className="space-y-5">
      <Link to="/assessments" className="inline-flex items-center gap-2 text-xs text-brand hover:underline">
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> Assessments
      </Link>
      <LifecycleNotice />
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-lg font-semibold text-text-primary">{assessment.name}</h1>
            <Badge tone={assessmentStatusTone(assessment.status)}>{assessment.status.replace("_", " ")}</Badge>
          </div>
          <p className="mt-1 text-xs text-text-secondary">
            {assessment.target_name} · {assessment.assessment_type.toUpperCase()} · Record only
          </p>
        </div>
        {canWrite && assessment.status === "draft" && (
          <Button size="sm" variant="secondary" onClick={() => setEditOpen(true)}>
            <Pencil className="h-3.5 w-3.5" aria-hidden="true" /> Edit draft
          </Button>
        )}
      </div>
      {actionErrorView}
      {makerCheckerBlocked && (
        <div role="alert" className="rounded-lg border border-status-warning/40 bg-status-warning/10 px-4 py-3 text-xs text-status-warning">
          Admin review is blocked by maker-checker separation: this Admin created or submitted the
          assessment and cannot approve or reject it. A different Admin must review it. This is a
          synthetic-safe record approval only; it does not authorize live target execution.
        </div>
      )}
      {pinnedPolicyWarning && (
        <div role="alert" className="rounded-lg border border-status-warning/40 bg-status-warning/10 px-4 py-3 text-xs text-status-warning">
          {pinnedPolicyWarning}
        </div>
      )}
      {runErrorView}
      <Card>
        <CardHeader><CardTitle>Assessment Lifecycle</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
            <p><span className="text-text-muted">Created:</span> {timestamp(assessment.created_at)}</p>
            <p><span className="text-text-muted">Approved:</span> {timestamp(assessment.approved_at)}</p>
            <p><span className="text-text-muted">Started:</span> {timestamp(assessment.started_at)}</p>
            <p><span className="text-text-muted">Completed:</span> {timestamp(assessment.completed_at)}</p>
            <p><span className="text-text-muted">Cancelled:</span> {timestamp(assessment.cancelled_at)}</p>
            {assessment.cancellation_reason && (
              <p><span className="text-text-muted">Cancellation reason:</span> {assessment.cancellation_reason}</p>
            )}
          </div>
          {(canSubmit || canApprove || canReject || canStart || canComplete || canCancel ||
            (canWrite && pinnedPolicyUsable && ["approved", "in_progress"].includes(assessment.status))) && (
            <div className="flex flex-wrap gap-2 border-t border-border pt-3">
              {canSubmit && (
                <Button size="sm" loading={lifecycleMutation.isPending} onClick={() => lifecycleMutation.mutate("submit")}>
                  Submit for approval
                </Button>
              )}
              {canWrite && pinnedPolicyUsable && ["approved", "in_progress"].includes(assessment.status) && (() => {
                const pinnedPolicy = assessment.pinned_scope_policy;
                const matchedPolicy = scopePoliciesQuery.data?.find((p) => p.id === pinnedPolicy.id);
                const allowedPaths = matchedPolicy?.allowed_path_prefixes?.join(", ") || "/";
                const excludedPaths = matchedPolicy?.excluded_paths?.length
                  ? matchedPolicy.excluded_paths.join(", ")
                  : "None";
                return (
                  <div className="flex w-full flex-wrap items-end gap-2">
                    <label className="space-y-1 text-xs text-text-secondary">
                      Execution mode
                      <Select
                        aria-label="Assessment execution mode"
                        value={executionMode}
                        onChange={(event) => setExecutionMode(event.target.value as ExecutionMode)}
                      >
                        <option value="synthetic">Synthetic</option>
                        <option value="controlled_local">Controlled Local Fixture</option>
                        <option value="authorized_architecture">Authorized Architecture (not executable)</option>
                        <option value="authorized_config" disabled={!authorizedConfigEnabled}>
                          {authorizedConfigEnabled
                            ? "Authorized HTTPS Configuration"
                            : adapterCatalogQuery.isLoading
                              ? "Authorized HTTPS Configuration (checking server catalog)"
                              : adapterCatalogQuery.isError
                                ? "Authorized HTTPS Configuration (catalog unavailable)"
                                : "Authorized HTTPS Configuration (not enabled by server)"}
                        </option>
                        <option value="authorized_live" disabled={!authorizedLiveEnabled}>
                          {authorizedLiveEnabled
                            ? "Authorized Live Web & API Assessment"
                            : adapterCatalogQuery.isLoading
                              ? "Authorized Live Web & API Assessment (checking server catalog)"
                              : adapterCatalogQuery.isError
                                ? "Authorized Live Web & API Assessment (catalog unavailable)"
                                : "Authorized Live Web & API Assessment (not enabled by server)"}
                        </option>
                      </Select>
                    </label>
                    <Button
                      size="sm"
                      loading={createRunMutation.isPending}
                      disabled={
                        (executionMode === "authorized_config" && !authorizedConfigEnabled) ||
                        (executionMode === "authorized_live" &&
                          (!authorizedLiveEnabled || selectedModules.length === 0))
                      }
                      onClick={() => createRunMutation.mutate()}
                    >
                      {executionMode === "synthetic"
                        ? "Create synthetic run"
                        : executionMode === "authorized_config"
                          ? "Create authorized HTTPS configuration run"
                          : executionMode === "authorized_live"
                            ? "Create authorized live assessment run"
                            : "Create run plan"}
                    </Button>
                    <p className="basis-full text-xs text-text-muted">
                      {executionMode === "controlled_local"
                        ? "Requires an approved authorization evidence reference and scope for controlled-fixture:8081 (/web and /api). The fixed adapter does not contact the target record."
                        : executionMode === "authorized_config"
                          ? authorizedConfigEnabled
                            ? "Pre-run warning: this mode sends one read-only HTTPS GET to the exact approved hostname, follows no redirects, performs no crawl, uses no authentication, and makes no state changes. The hostname must be covered by both the approved authorization and active scope policy, and ownership must be independently verified before running. The default Compose worker is on an internal-only network with no external egress; external execution requires a separately reviewed egress path."
                            : adapterCatalogQuery.isLoading
                              ? "Checking the server catalog; this mode stays unavailable until authorized.https-config.v1 is explicitly enabled."
                              : adapterCatalogQuery.isError
                                ? "Unavailable: the server catalog could not be verified, so authorized.https-config.v1 remains disabled."
                                : "Unavailable: the server adapter catalog does not explicitly enable authorized.https-config.v1."
                          : executionMode === "authorized_live"
                            ? authorizedLiveEnabled
                              ? "Bounded read-only live HTTP/API assessment within the pinned scope policy's allowed hostnames, path prefixes, excluded paths, and rate limit."
                              : adapterCatalogQuery.isLoading
                                ? "Checking the server catalog; this mode stays unavailable until authorized.live-http.v1 is explicitly enabled."
                                : adapterCatalogQuery.isError
                                  ? "Unavailable: the server catalog could not be verified, so authorized.live-http.v1 remains disabled."
                                  : "Unavailable: the server adapter catalog does not explicitly enable authorized.live-http.v1."
                            : executionMode === "authorized_architecture"
                              ? "Governance-only plan. External target execution is disabled and dispatch will be rejected."
                              : "Data-only synthetic execution; no target network requests."}
                    </p>
                    {executionMode === "authorized_live" && (
                      <div className="basis-full space-y-3 rounded-md border border-border bg-surface/60 p-3 text-xs">
                        <div className="space-y-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <p className="font-semibold text-text-primary">Assessment Modules</p>
                            <div className="flex gap-2">
                              <button
                                type="button"
                                className="text-brand hover:underline"
                                onClick={() => setSelectedModules(UNIVERSAL_ASSESSMENT_MODULES.map((m) => m.id))}
                              >
                                Select all
                              </button>
                              <button
                                type="button"
                                className="text-text-muted hover:underline"
                                onClick={() => setSelectedModules([])}
                              >
                                Clear all
                              </button>
                            </div>
                          </div>
                          <div className="grid gap-2 sm:grid-cols-2">
                            {UNIVERSAL_ASSESSMENT_MODULES.map((mod) => {
                              const checked = selectedModules.includes(mod.id);
                              return (
                                <label
                                  key={mod.id}
                                  className="flex cursor-pointer items-start gap-2 rounded border border-border bg-surface p-2"
                                >
                                  <input
                                    type="checkbox"
                                    className="mt-0.5"
                                    checked={checked}
                                    onChange={(e) => {
                                      setSelectedModules((prev) =>
                                        e.target.checked
                                          ? [...prev, mod.id]
                                          : prev.filter((item) => item !== mod.id),
                                      );
                                    }}
                                  />
                                  <span className="space-y-0.5">
                                    <span className="block font-medium text-text-primary">{mod.label}</span>
                                    <span className="block text-[11px] text-text-muted">{mod.description}</span>
                                    <span className="block font-mono text-[10px] text-text-secondary">
                                      Provenance: {mod.provenance}
                                    </span>
                                  </span>
                                </label>
                              );
                            })}
                          </div>
                          {selectedModules.length === 0 && (
                            <p className="text-status-warning">Select at least one assessment module to create a draft run.</p>
                          )}
                        </div>
                        <div className="space-y-1.5 border-t border-border pt-3" aria-label="Execution Plan Review">
                          <p className="font-semibold text-text-primary">Execution Plan Review</p>
                          <div className="grid gap-2 sm:grid-cols-2">
                            <p>
                              <span className="text-text-muted">Target:</span>{" "}
                              {assessment.target_name}
                              {targetDetailQuery.data?.base_url ? ` (${targetDetailQuery.data.base_url})` : ""}
                            </p>
                            <p>
                              <span className="text-text-muted">Pinned scope policy:</span>{" "}
                              v{pinnedPolicy.version} ({pinnedPolicy.policy_status}, {pinnedPolicy.authorization_status})
                            </p>
                            <p>
                              <span className="text-text-muted">Allowed paths:</span>{" "}
                              <span className="font-mono">{allowedPaths}</span>
                            </p>
                            <p>
                              <span className="text-text-muted">Excluded paths:</span>{" "}
                              <span className="font-mono">{excludedPaths}</span>
                            </p>
                            <p>
                              <span className="text-text-muted">Rate limit:</span>{" "}
                              {pinnedPolicy.max_requests_per_sec} req/s ({pinnedPolicy.scan_intensity})
                            </p>
                            <p>
                              <span className="text-text-muted">Selected modules:</span>{" "}
                              {selectedModules.length > 0
                                ? UNIVERSAL_ASSESSMENT_MODULES.filter((m) => selectedModules.includes(m.id))
                                    .map((m) => m.label)
                                    .join(", ")
                                : "None"}
                            </p>
                          </div>
                          <p className="pt-1 text-[11px] text-text-muted">
                            Creates a draft <span className="font-mono">authorized_live</span> run
                            (does not execute immediately; requires submit, separate admin approval,
                            and dispatch). &ldquo;Mark assessment in progress (record only)&rdquo;
                            only updates the assessment governance status.
                          </p>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })()}
              {canReview && (
                <>
                  {canApprove && (
                    <Button size="sm" onClick={() => setReviewDecision("approve")}>Approve</Button>
                  )}
                  <Button size="sm" variant="danger" onClick={() => setReviewDecision("reject")}>Reject</Button>
                </>
              )}
              {canStart && (
                <Button size="sm" variant="secondary" onClick={() => lifecycleMutation.mutate("start")}>
                  Mark assessment in progress (record only)
                </Button>
              )}
              {canComplete && (
                <Button size="sm" onClick={() => lifecycleMutation.mutate("complete")}>Complete</Button>
              )}
              {canCancel && (
                <Button size="sm" variant="danger" onClick={() => lifecycleMutation.mutate("cancel")}>Cancel</Button>
              )}
            </div>
          )}
          {!canWrite && <Badge>Read-Only (Viewer)</Badge>}
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Pinned Scope Policy</CardTitle></CardHeader>
        <CardContent className="grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
          <p><span className="text-text-muted">Policy ID:</span> <span className="font-mono">{assessment.pinned_scope_policy.id}</span></p>
          <p><span className="text-text-muted">Version:</span> {assessment.pinned_scope_policy.version}</p>
          <p><span className="text-text-muted">Authorization:</span> {assessment.pinned_scope_policy.authorization_status}</p>
          <p><span className="text-text-muted">Policy status:</span> {assessment.pinned_scope_policy.policy_status}</p>
          <p><span className="text-text-muted">Expires:</span> {timestamp(assessment.pinned_scope_policy.expires_at)}</p>
          <p><span className="text-text-muted">Maximum requests/sec (policy metadata):</span> {assessment.pinned_scope_policy.max_requests_per_sec}</p>
        </CardContent>
      </Card>
      <AuthorizationRecordsPanel assessmentId={assessment.id} />
      <SyntheticProfilesPanel assessment={assessment} />
      <Card>
        <CardHeader><CardTitle>Stored Synthetic Records</CardTitle></CardHeader>
        <CardContent>
          {summaryQuery.isError ? (
            isForbidden(summaryQuery.error) ? (
              <PermissionDenied message="Your role cannot view assessment record counts." />
            ) : (
              <ErrorState message={errorText(summaryQuery.error, "Unable to load record counts.")} onRetry={() => summaryQuery.refetch()} />
            )
          ) : summaryQuery.isLoading ? (
            <p role="status" className="text-xs text-text-secondary">Loading counts...</p>
          ) : summaryQuery.data ? (
            <div className="grid gap-3 sm:grid-cols-3">
              <div><p className="text-xs text-text-muted">Findings</p><p className="text-xl font-semibold">{summaryQuery.data.total_findings}</p></div>
              <div><p className="text-xs text-text-muted">Evidence metadata</p><p className="text-xl font-semibold">{summaryQuery.data.total_evidence}</p></div>
              <div><p className="text-xs text-text-muted">Assessment status</p><p className="text-sm font-medium">{summaryQuery.data.status}</p></div>
            </div>
          ) : null}
          <Link to={`/findings?assessment_id=${assessment.id}`} className="mt-4 inline-flex items-center gap-2 text-xs text-brand hover:underline">
            <ClipboardCheck className="h-3.5 w-3.5" aria-hidden="true" /> View synthetic findings
          </Link>
          <Link to={`/runs?assessment_id=${encodeURIComponent(assessment.id)}`} className="ml-4 inline-flex items-center gap-2 text-xs text-brand hover:underline">
            View assessment runs
          </Link>
        </CardContent>
      </Card>
      <ReviewDialog
        decision={reviewDecision}
        busy={reviewMutation.isPending}
        onClose={() => setReviewDecision(null)}
        onSubmit={(decision, note) =>
          reviewMutation.mutate({ decision, review_note: note || undefined })
        }
      />
      <AssessmentFormModal
        open={editOpen}
        initialAssessment={assessment}
        targets={NO_TARGETS}
        onClose={() => setEditOpen(false)}
        onSubmit={async (payload) => {
          setActionError(null);
          await editMutation.mutateAsync(payload as AssessmentUpdatePayload);
        }}
      />
      <Button variant="secondary" size="sm" onClick={() => navigate("/assessments")}>Back to list</Button>
    </div>
  );
}
