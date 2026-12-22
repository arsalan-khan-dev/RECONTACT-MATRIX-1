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
import type { TargetRead } from "../../types/governance";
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
  const [executionMode, setExecutionMode] = useState<
    "synthetic" | "controlled_local" | "authorized_architecture" | "authorized_config"
  >("synthetic");
  const [editOpen, setEditOpen] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);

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
          : { execution_mode: executionMode, profile_id: "synthetic_only", profile_version: "1" },
      ),
    onSuccess: async (run) => {
      await refresh();
      navigate(`/runs/${run.id}`);
    },
    onError: setActionError,
  });
  const reviewMutation = useMutation({
    mutationFn: ({ decision, review_note }: { decision: "approve" | "reject"; review_note?: string }) =>
      apiClient.reviewAssessment(id, {
        decision,
        review_note: review_note ?? "",
        expected_updated_at: assessment?.updated_at,
      }),
    onSuccess: async () => {
      setReviewDecision(null);
      await refresh();
      await detailQuery.refetch();
    },
    onError: setActionError,
  });
  const editMutation = useMutation({
    mutationFn: (payload: AssessmentUpdatePayload) => apiClient.updateAssessment(id, payload),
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
              {canWrite && pinnedPolicyUsable && ["approved", "in_progress"].includes(assessment.status) && (
                <div className="flex flex-wrap items-end gap-2">
                  <label className="space-y-1 text-xs text-text-secondary">
                    Execution mode
                    <Select
                      aria-label="Assessment execution mode"
                      value={executionMode}
                      onChange={(event) => setExecutionMode(event.target.value as typeof executionMode)}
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
                    </Select>
                  </label>
                  <Button
                    size="sm"
                    loading={createRunMutation.isPending}
                    disabled={executionMode === "authorized_config" && !authorizedConfigEnabled}
                    onClick={() => createRunMutation.mutate()}
                  >
                    {executionMode === "synthetic"
                      ? "Create synthetic run"
                      : executionMode === "authorized_config"
                        ? "Create authorized HTTPS configuration run"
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
                      : executionMode === "authorized_architecture"
                        ? "Governance-only plan. External target execution is disabled and dispatch will be rejected."
                        : "Data-only synthetic execution; no target network requests."}
                  </p>
                </div>
              )}
              {canReview && (
                <>
                  {canApprove && (
                    <Button size="sm" onClick={() => setReviewDecision("approve")}>Approve</Button>
                  )}
                  <Button size="sm" variant="danger" onClick={() => setReviewDecision("reject")}>Reject</Button>
                </>
              )}
              {canStart && (
                <Button size="sm" onClick={() => lifecycleMutation.mutate("start")}>Start record workflow</Button>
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
