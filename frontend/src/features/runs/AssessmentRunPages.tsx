import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, Copy, ShieldCheck } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { DataTable, type TableColumn } from "../../components/ui/DataTable";
import { Pagination } from "../../components/ui/Pagination";
import { PermissionDenied } from "../../components/ui/PermissionDenied";
import { Select } from "../../components/ui/Select";
import { EmptyState, ErrorState, LoadingSpinner } from "../../components/ui/States";
import { ApiClientError, apiClient } from "../../lib/apiClient";
import { useAuth } from "../auth/AuthContext";
import { assessmentRunStatusTone, runDispatchStatusTone } from "../../lib/statusBadges";
import { UNIVERSAL_ASSESSMENT_MODULES, type ExecutionMode } from "../../types/governance";
import type {
  AssessmentRunRead,
  AssessmentRunStatus,
} from "../../types/runs";

const RUN_PAGE_SIZE = 20;
const EVENT_PAGE_SIZE = 25;

const RUN_STATUSES: AssessmentRunStatus[] = [
  "draft",
  "pending_approval",
  "approved",
  "queued",
  "dispatching",
  "running",
  "pause_requested",
  "paused",
  "resume_requested",
  "cancelling",
  "cancelled",
  "completed",
  "failed",
  "expired",
  "rejected",
];

function isForbidden(error: unknown): boolean {
  return error instanceof ApiClientError && error.status === 403;
}

function isNotFound(error: unknown): boolean {
  return error instanceof ApiClientError && error.status === 404;
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

function label(value: string): string {
  return value.replace(/_/g, " ");
}

function timestamp(value: string | null | undefined): string {
  return value ? new Date(value).toLocaleString() : "—";
}

function ReadOnlyNotice() {
  return (
    <div className="flex items-start gap-2.5 rounded-lg border border-border bg-surface px-4 py-3 text-xs text-text-secondary">
      <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-brand" aria-hidden="true" />
      <span>
        <Badge>Execution mode enforced</Badge>{" "}
        This view shows server-authoritative run records and event history. Controlled-local mode
        is limited to the built-in fixture. Authorized HTTPS configuration runs are dispatchable
        only when the server catalog explicitly enables their adapter.
      </span>
    </div>
  );
}

function runColumns(): TableColumn<AssessmentRunRead>[] {
  return [
    {
      key: "run",
      header: "Run",
      render: (run) => (
        <Link className="font-medium text-brand hover:underline" to={`/runs/${run.id}`}>
          Run #{run.run_number}
        </Link>
      ),
    },
    {
      key: "assessment",
      header: "Assessment",
      render: (run) => (
        <Link className="text-brand hover:underline" to={`/assessments/${run.assessment_id}`}>
          {run.assessment_name || run.assessment_id}
        </Link>
      ),
    },
    {
      key: "target",
      header: "Target",
      render: (run) => (
        <div className="space-y-1">
          <span className="block font-mono text-xs text-text-secondary">{run.target_id ?? "—"}</span>
          {run.target_hostname && (
            <span className="block font-mono text-xs text-text-muted">{run.target_hostname}</span>
          )}
        </div>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (run) => (
        <Badge tone={assessmentRunStatusTone(run.status)} className="capitalize">
          {label(run.status)}
        </Badge>
      ),
    },
    {
      key: "execution_mode",
      header: "Execution Mode",
      render: (run) => (
        <Badge>
          {(run.execution_mode as ExecutionMode) === "synthetic"
            ? "Synthetic (data-only)"
            : (run.execution_mode as ExecutionMode) === "controlled_local"
              ? "Controlled local fixture"
              : (run.execution_mode as ExecutionMode) === "authorized_config"
                ? "Authorized HTTPS configuration"
                : (run.execution_mode as ExecutionMode) === "authorized_live"
                  ? "Authorized live web & API"
                  : "Governance only"}
        </Badge>
      ),
    },
    {
      key: "profile",
      header: "Profile",
      render: (run) => (
        <span className="font-mono text-xs text-text-secondary">
          {run.profile_id} · v{run.profile_version}
        </span>
      ),
    },
    {
      key: "requested",
      header: "Requested",
      render: (run) => (
        <span className="font-mono text-xs text-text-secondary">{timestamp(run.requested_at)}</span>
      ),
    },
  ];
}

export function AssessmentRunsPage() {
  const [searchParams] = useSearchParams();
  const assessmentId = searchParams.get("assessment_id") || undefined;
  const [status, setStatus] = useState<AssessmentRunStatus | "">("");
  const [offset, setOffset] = useState(0);
  const runsQuery = useQuery({
    queryKey: ["assessment-runs", { assessmentId, status, offset }],
    queryFn: () =>
      apiClient.listAssessmentRuns({
        assessment_id: assessmentId,
        status: status || undefined,
        limit: RUN_PAGE_SIZE,
        offset,
      }),
  });

  if (isForbidden(runsQuery.error)) {
    return <PermissionDenied message="Your role cannot view assessment run records." />;
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-text-primary">Assessment Runs</h1>
          <p className="text-xs text-text-secondary">
            Controlled synthetic run lifecycle, event history, and dispatch status.
          </p>
        </div>
      </div>
      <ReadOnlyNotice />
      {assessmentId && (
        <div className="flex flex-wrap items-center gap-2 text-xs text-text-secondary">
          <span>Filtered to assessment</span>
          <span className="font-mono">{assessmentId}</span>
          <Link className="text-brand hover:underline" to="/runs">Clear filter</Link>
        </div>
      )}
      <Card>
        <CardContent>
          <Select
            aria-label="Filter runs by status"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as AssessmentRunStatus | "");
              setOffset(0);
            }}
          >
            <option value="">All statuses</option>
            {RUN_STATUSES.map((value) => (
              <option key={value} value={value}>{label(value)}</option>
            ))}
          </Select>
        </CardContent>
      </Card>
      {runsQuery.isError ? (
        <ErrorState
          title="Runs Unavailable"
          message={errorText(runsQuery.error, "Unable to load assessment runs.")}
          onRetry={() => runsQuery.refetch()}
        />
      ) : (
        <div className="rounded-lg border border-border bg-card">
          <DataTable
            columns={runColumns()}
            rows={runsQuery.data?.items ?? []}
            rowKey={(run) => run.id}
            isLoading={runsQuery.isLoading}
            emptyTitle="No assessment runs found"
            emptyDescription={
              assessmentId
                ? "This assessment has no runs matching the selected filters."
                : "No runs are available for the selected filters."
            }
          />
          {runsQuery.data && (
            <Pagination
              total={runsQuery.data.total}
              limit={runsQuery.data.limit}
              offset={runsQuery.data.offset}
              onPageChange={setOffset}
            />
          )}
        </div>
      )}
    </div>
  );
}

function EventTimeline({ runId }: { runId: string }) {
  const [offset, setOffset] = useState(0);
  const eventsQuery = useQuery({
    queryKey: ["assessment-run-events", runId, offset],
    queryFn: () => apiClient.listAssessmentRunEvents(runId, { limit: EVENT_PAGE_SIZE, offset }),
    enabled: Boolean(runId),
  });

  if (isForbidden(eventsQuery.error)) {
    return <PermissionDenied message="Your role cannot view this run's event history." />;
  }
  if (eventsQuery.isLoading) {
    return <LoadingSpinner label="Loading run events..." />;
  }
  if (eventsQuery.isError) {
    return (
      <ErrorState
        title="Run Events Unavailable"
        message={errorText(eventsQuery.error, "Unable to load run events.")}
        onRetry={() => eventsQuery.refetch()}
      />
    );
  }
  if (!eventsQuery.data?.items.length) {
    return (
      <EmptyState
        title="No run events"
        description="No lifecycle events have been recorded for this run."
      />
    );
  }

  return (
    <>
      <ol className="divide-y divide-border">
        {eventsQuery.data.items.map((event) => (
          <li key={event.id} className="flex flex-wrap items-start justify-between gap-3 py-3 first:pt-0">
            <div className="min-w-0 space-y-1">
              <p className="text-sm font-medium text-text-primary">{label(event.event_type)}</p>
              <div className="flex flex-wrap items-center gap-2 text-xs text-text-secondary">
                {event.previous_status ? (
                  <>
                    <Badge tone={assessmentRunStatusTone(event.previous_status)} className="capitalize">
                      {label(event.previous_status)}
                    </Badge>
                    <span aria-hidden="true">→</span>
                  </>
                ) : null}
                <Badge tone={assessmentRunStatusTone(event.new_status)} className="capitalize">
                  {label(event.new_status)}
                </Badge>
                <span>Sequence {event.sequence_no}</span>
              </div>
              <p className="break-all font-mono text-[11px] text-text-muted">
                Correlation ID: {event.correlation_id}
              </p>
            </div>
            <time className="shrink-0 font-mono text-xs text-text-secondary" dateTime={event.created_at}>
              {timestamp(event.created_at)}
            </time>
          </li>
        ))}
      </ol>
      <Pagination
        total={eventsQuery.data.total}
        limit={eventsQuery.data.limit}
        offset={eventsQuery.data.offset}
        onPageChange={setOffset}
      />
    </>
  );
}

function DispatchStatus({ runId }: { runId: string }) {
  const dispatchQuery = useQuery({
    queryKey: ["assessment-run-dispatch", runId],
    queryFn: () => apiClient.getRunDispatchStatus(runId),
    enabled: Boolean(runId),
  });

  if (dispatchQuery.isLoading) {
    return <LoadingSpinner label="Loading dispatch status..." />;
  }
  if (isForbidden(dispatchQuery.error)) {
    return <PermissionDenied message="Your role cannot view dispatch status." />;
  }
  if (isNotFound(dispatchQuery.error)) {
    return (
      <EmptyState
        title="No dispatch record"
        description="No dispatch outbox record exists for this run."
      />
    );
  }
  if (dispatchQuery.isError || !dispatchQuery.data) {
    return (
      <ErrorState
        title="Dispatch Status Unavailable"
        message={errorText(dispatchQuery.error, "Unable to load dispatch status.")}
        onRetry={() => dispatchQuery.refetch()}
      />
    );
  }

  const { dispatch, run_status: runStatus, run_revision: runRevision } = dispatchQuery.data;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
        <p>
          <span className="text-text-muted">Outbox status:</span>{" "}
          <Badge tone={runDispatchStatusTone(dispatch.status)} className="capitalize">
            {label(dispatch.status)}
          </Badge>
        </p>
        <p><span className="text-text-muted">Task contract:</span> {dispatch.task_name}</p>
        <p><span className="text-text-muted">Attempts:</span> {dispatch.attempt_count}</p>
        <p><span className="text-text-muted">Run status:</span> {label(runStatus)}</p>
        <p><span className="text-text-muted">Run revision:</span> {runRevision}</p>
        <p><span className="text-text-muted">Available at:</span> {timestamp(dispatch.available_at)}</p>
        <p><span className="text-text-muted">Delivered at:</span> {timestamp(dispatch.delivered_at)}</p>
        {dispatch.last_error_code && (
          <p><span className="text-text-muted">Last error code:</span> {dispatch.last_error_code}</p>
        )}
      </div>
      {dispatch.attempts.length > 0 && (
        <div className="space-y-2 border-t border-border pt-3">
          <h3 className="text-xs font-semibold text-text-primary">Dispatch attempts</h3>
          <ul className="space-y-2">
            {dispatch.attempts.map((attempt) => (
              <li key={attempt.id} className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span>Attempt {attempt.attempt_number} · {label(attempt.request_type)}</span>
                <Badge tone={runDispatchStatusTone(attempt.status === "retry_scheduled" ? "retry_wait" : attempt.status)} className="capitalize">
                  {label(attempt.status)}
                </Badge>
                <time className="font-mono text-text-secondary" dateTime={attempt.created_at}>
                  {timestamp(attempt.created_at)}
                </time>
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-xs text-text-muted">
        Delivery status describes the dispatch transport contract only; it is not evidence that an
        assessment executed.
      </p>
    </div>
  );
}

export function AssessmentRunDetailPage() {
  const { runId = "" } = useParams();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [decisionRationale, setDecisionRationale] = useState("");
  const [planHashCopied, setPlanHashCopied] = useState(false);
  const [cancelReason, setCancelReason] = useState("Operator requested cancellation.");
  const [recoveryReason, setRecoveryReason] = useState(
    "Worker task exited after the controlled-local execution deadline.",
  );
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const runQuery = useQuery({
    queryKey: ["assessment-run", runId],
    queryFn: () => apiClient.getAssessmentRun(runId),
    enabled: Boolean(runId),
    refetchInterval: (query) => {
      const st = query.state.data?.status;
      return st && ["queued", "dispatching", "running", "pause_requested", "resume_requested", "cancelling"].includes(st)
        ? 3000
        : false;
    },
  });
  const runMode = runQuery.data?.execution_mode as ExecutionMode | undefined;
  const adapterCatalogQuery = useQuery({
    queryKey: ["assessment-adapters"],
    queryFn: () => apiClient.listAssessmentAdapters(),
    enabled: runMode === "authorized_config" || runMode === "authorized_live",
  });
  const authorizedConfigEnabled = adapterCatalogQuery.data?.some(
    (adapter) =>
      adapter.adapter_id === "authorized.https-config.v1" &&
      adapter.execution_mode === "authorized_config" &&
      adapter.enabled,
  ) ?? false;
  const authorizedLiveEnabled = adapterCatalogQuery.data?.some(
    (adapter) =>
      adapter.adapter_id === "authorized.live-http.v1" &&
      adapter.execution_mode === "authorized_live" &&
      adapter.enabled,
  ) ?? false;
  const refreshRun = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["assessment-run", runId] }),
      queryClient.invalidateQueries({ queryKey: ["assessment-runs"] }),
      queryClient.invalidateQueries({ queryKey: ["assessment-run-dispatch", runId] }),
      queryClient.invalidateQueries({ queryKey: ["assessment-run-events", runId] }),
    ]);
  };
  const submitMutation = useMutation({
    mutationFn: () => apiClient.submitAssessmentRun(runId, {
      rationale: decisionRationale || "Submit synthetic-only run for controlled review.",
      expected_revision: runQuery.data?.revision,
    }),
    onSuccess: async () => {
      setActionMessage("Run submitted for approval.");
      await refreshRun();
    },
  });
  const approveMutation = useMutation({
    mutationFn: (decision: "approve" | "reject") => {
      if (decisionRationale.trim().length < 10) throw new Error("Decision rationale must contain at least 10 characters.");
      const payload = {
        decision,
        rationale: decisionRationale.trim(),
        plan_hash: runQuery.data?.plan_hash,
        expected_revision: runQuery.data?.revision,
      };
      return decision === "approve"
        ? apiClient.approveAssessmentRun(runId, payload)
        : apiClient.rejectAssessmentRun(runId, payload);
    },
    onSuccess: async (_data, decision) => {
      setActionMessage(decision === "approve" ? "Run approved." : "Run rejected.");
      await refreshRun();
    },
  });
  const dispatchMutation = useMutation({
    mutationFn: () => apiClient.dispatchAssessmentRun(runId, {
      idempotency_key: `dispatch-${runId}-${runQuery.data?.revision}`,
      expected_revision: runQuery.data?.revision ?? 1,
      plan_hash: runQuery.data?.plan_hash ?? "",
    }),
    onSuccess: async () => {
      setActionMessage(
        runMode === "controlled_local"
          ? "Controlled-local fixture run dispatched to the local queue."
          : runMode === "authorized_config"
            ? "Authorized HTTPS configuration run dispatched to the local queue."
            : runMode === "authorized_live"
              ? "Authorized live web & API assessment run dispatched to the local queue."
              : "Synthetic run dispatched to the local queue.",
      );
      await refreshRun();
    },
  });
  const cancelMutation = useMutation({
    mutationFn: () =>
      apiClient.cancelAssessmentRun(runId, { reason: cancelReason.trim() }),
    onSuccess: async () => {
      setActionMessage("Run cancellation requested.");
      await refreshRun();
    },
  });
  const recoverMutation = useMutation({
    mutationFn: () =>
      apiClient.recoverStaleAssessmentRun(runId, { reason: recoveryReason.trim() }),
    onSuccess: async () => {
      setActionMessage("Expired run marked failed after worker inactivity was verified.");
      await refreshRun();
    },
  });
  const pauseMutation = useMutation({
    mutationFn: () => apiClient.pauseAssessmentRun(runId, {
      expected_revision: runQuery.data?.revision ?? 1,
      expected_updated_at: runQuery.data?.updated_at,
    }),
    onSuccess: async () => {
      setActionMessage("Run paused.");
      await refreshRun();
    },
  });
  const resumeMutation = useMutation({
    mutationFn: () => apiClient.resumeAssessmentRun(runId, {
      expected_revision: runQuery.data?.revision ?? 1,
      expected_updated_at: runQuery.data?.updated_at,
    }),
    onSuccess: async () => {
      setActionMessage("Run resumed.");
      await refreshRun();
    },
  });

  if (runQuery.isLoading) {
    return <LoadingSpinner label="Loading assessment run..." />;
  }
  if (isForbidden(runQuery.error)) {
    return <PermissionDenied message="Your role cannot view this assessment run." />;
  }
  if (runQuery.isError || !runQuery.data) {
    return (
      <ErrorState
        title="Assessment Run Unavailable"
        message={errorText(runQuery.error, "Assessment run could not be loaded.")}
        onRetry={() => runQuery.refetch()}
      />
    );
  }

  const run = runQuery.data;
  const lifecycleFields = [
    ["Requested", run.requested_at],
    ["Queued", run.queued_at],
    ["Started", run.started_at],
    ["Paused", run.paused_at],
    ["Cancellation requested", run.cancelling_at],
    ["Cancelled", run.cancelled_at],
    ["Completed", run.completed_at],
    ["Deadline", run.deadline_at],
  ] as const;
  const staleRecoveryAvailable =
    run.status === "running" &&
    run.execution_mode === "controlled_local" &&
    run.deadline_at !== null &&
    Date.parse(run.deadline_at) + 60_000 <= Date.now();

  return (
    <div className="space-y-5">
      <Link to={`/runs?assessment_id=${encodeURIComponent(run.assessment_id)}`} className="inline-flex items-center gap-2 text-xs text-brand hover:underline">
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> Assessment Runs
      </Link>
      <ReadOnlyNotice />
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-lg font-semibold text-text-primary">
              {run.assessment_name} · Run #{run.run_number}
            </h1>
            <Badge tone={assessmentRunStatusTone(run.status)} className="capitalize">
              {label(run.status)}
            </Badge>
          </div>
          <p className="mt-1 text-xs text-text-secondary">
            Target record: {run.target_name} · Mode: {label(run.execution_mode)} · Adapter: {run.adapter_id}
          </p>
        </div>
        <Link to={`/assessments/${run.assessment_id}`} className="text-xs text-brand hover:underline">
          View assessment
        </Link>
      </div>
      <Card>
        <CardHeader><CardTitle>Controlled Run Actions</CardTitle></CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-text-secondary">
            {(run.execution_mode as ExecutionMode) === "controlled_local"
              ? "This run uses fixed read-only requests to the built-in internal fixture. No target-record URL is contacted."
              : (run.execution_mode as ExecutionMode) === "authorized_architecture"
                ? "This mode is governance-only. No target execution adapter is enabled."
                : (run.execution_mode as ExecutionMode) === "authorized_config"
                  ? "This mode is limited to one read-only HTTPS GET to the exact approved hostname: no redirects, crawl, authentication, or state changes. The hostname must be covered by the approved authorization and active scope policy, and ownership must be independently verified. The default Compose worker is on an internal-only network with no external egress; external execution requires a separately reviewed egress path. Dispatch is available only while the server catalog enables the adapter."
                  : (run.execution_mode as ExecutionMode) === "authorized_live"
                    ? "This mode performs bounded read-only live HTTP/API requests within the pinned scope policy's allowed hostnames, path prefixes, excluded paths, and rate limit. Dispatch is available only while the server catalog enables authorized.live-http.v1."
                    : "Synthetic execution is data-only and makes no network requests."}
          </p>
          {(run.status === "draft" || run.status === "pending_approval") && (user?.role === "admin" || user?.role === "analyst") && (
            <div className="space-y-2">
              {run.status === "draft" && (
                <Button size="sm" loading={submitMutation.isPending} onClick={() => { setActionMessage(null); submitMutation.mutate(); }}>
                  Submit for approval
                </Button>
              )}
              {run.status === "pending_approval" && (
                <>
                  <div className="rounded-md border border-border bg-surface/60 p-3 space-y-3 text-xs">
                    <p className="font-semibold text-text-primary">Approval Review Summary</p>
                    <div className="grid gap-3 md:grid-cols-3">
                      <div className="space-y-1">
                        <p className="font-medium text-text-primary">Authorization</p>
                        <p><span className="text-text-muted">Authorization ID:</span> <span className="break-all font-mono">{run.authorization_id ?? "None"}</span></p>
                        <p><span className="text-text-muted">Submitted by:</span> <span className="break-all font-mono">{run.submitted_by}</span></p>
                        {run.target_hostname && (
                          <p><span className="text-text-muted">Target hostname:</span> <span className="font-mono">{run.target_hostname}</span></p>
                        )}
                      </div>
                      <div className="space-y-1">
                        <p className="font-medium text-text-primary">Scope</p>
                        <p><span className="text-text-muted">Scope Policy ID:</span> <span className="break-all font-mono">{run.scope_policy_id}</span></p>
                        <p><span className="text-text-muted">Scope policy version:</span> v{run.scope_policy_version}</p>
                      </div>
                      <div className="space-y-1">
                        <p className="font-medium text-text-primary">Execution Configuration</p>
                        <p><span className="text-text-muted">Mode:</span> {label(run.execution_mode)}</p>
                        <p><span className="text-text-muted">Adapter:</span> <span className="font-mono">{run.adapter_id}</span></p>
                        <p><span className="text-text-muted">Expected revision:</span> {run.revision}</p>
                      </div>
                    </div>
                    <div className="space-y-1 border-t border-border pt-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-text-muted">Plan hash:</span>
                        <Button
                          type="button"
                          size="sm"
                          variant="secondary"
                          onClick={async () => {
                            await navigator.clipboard?.writeText(run.plan_hash);
                            setPlanHashCopied(true);
                          }}
                        >
                          {planHashCopied ? (
                            <><Check className="h-3.5 w-3.5" aria-hidden="true" /> Copied</>
                          ) : (
                            <><Copy className="h-3.5 w-3.5" aria-hidden="true" /> Copy plan hash</>
                          )}
                        </Button>
                      </div>
                      <p className="break-all font-mono text-[11px] text-text-primary">{run.plan_hash}</p>
                    </div>
                    {run.selected_modules && run.selected_modules.length > 0 && (
                      <div className="space-y-1 border-t border-border pt-2">
                        <p className="text-text-muted">Selected modules ({run.selected_modules.length}):</p>
                        <ul className="grid gap-1 sm:grid-cols-2">
                          {run.selected_modules.map((modId) => {
                            const modMeta = UNIVERSAL_ASSESSMENT_MODULES.find((m) => m.id === modId);
                            return (
                              <li key={modId} className="rounded border border-border bg-card px-2 py-1 text-text-primary">
                                {modMeta ? `${modMeta.label} (${modId})` : modId}
                              </li>
                            );
                          })}
                        </ul>
                      </div>
                    )}
                  </div>
                  <label htmlFor="run-decision-rationale" className="block text-xs text-text-muted">Decision rationale</label>
                  <textarea
                    id="run-decision-rationale"
                    className="min-h-20 w-full rounded-md border border-border bg-surface px-3 py-2 text-xs text-text-primary"
                    value={decisionRationale}
                    minLength={10}
                    maxLength={1000}
                    onChange={(event) => setDecisionRationale(event.target.value)}
                  />
                  {user.role === "admin" && (
                    <div className="flex gap-2">
                      <Button size="sm" loading={approveMutation.isPending} onClick={() => { setActionMessage(null); approveMutation.mutate("approve"); }}>
                        Approve run
                      </Button>
                      <Button size="sm" variant="danger" loading={approveMutation.isPending} onClick={() => { setActionMessage(null); approveMutation.mutate("reject"); }}>
                        Reject run
                      </Button>
                    </div>
                  )}
                </>
              )}
            </div>
          )}
          {run.status === "approved" && user?.role === "admin" &&
            (run.execution_mode as ExecutionMode) !== "authorized_architecture" &&
            ((run.execution_mode as ExecutionMode) !== "authorized_config" || authorizedConfigEnabled) &&
            ((run.execution_mode as ExecutionMode) !== "authorized_live" || authorizedLiveEnabled) && (
            <Button size="sm" loading={dispatchMutation.isPending} onClick={() => { setActionMessage(null); dispatchMutation.mutate(); }}>
              Dispatch {(run.execution_mode as ExecutionMode) === "controlled_local"
                ? "controlled-local fixture"
                : (run.execution_mode as ExecutionMode) === "authorized_config"
                  ? "authorized HTTPS configuration"
                  : (run.execution_mode as ExecutionMode) === "authorized_live"
                    ? "authorized live web & API"
                    : "synthetic"} run
            </Button>
          )}
          {run.status === "approved" && (run.execution_mode as ExecutionMode) === "authorized_architecture" && (
            <p className="text-xs text-status-warning">Dispatch unavailable: external target execution is disabled.</p>
          )}
          {run.status === "approved" && (run.execution_mode as ExecutionMode) === "authorized_config" && !authorizedConfigEnabled && (
            <p className="text-xs text-status-warning">
              Dispatch unavailable: {adapterCatalogQuery.isLoading
                ? "checking the server catalog."
                : adapterCatalogQuery.isError
                  ? "the server catalog could not be verified."
                  : "the server catalog does not explicitly enable authorized.https-config.v1."}
            </p>
          )}
          {run.status === "approved" && (run.execution_mode as ExecutionMode) === "authorized_live" && !authorizedLiveEnabled && (
            <p className="text-xs text-status-warning">
              Dispatch unavailable: {adapterCatalogQuery.isLoading
                ? "checking the server catalog."
                : adapterCatalogQuery.isError
                  ? "the server catalog could not be verified."
                  : "the server catalog does not explicitly enable authorized.live-http.v1."}
            </p>
          )}
          {["running", "paused"].includes(run.status) &&
            (user?.role === "admin" || user?.role === "analyst") && (
              <div className="flex gap-2 border-t border-border pt-3">
                {run.status === "running" && (
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={pauseMutation.isPending}
                    onClick={() => { setActionMessage(null); pauseMutation.mutate(); }}
                  >
                    Pause run
                  </Button>
                )}
                {run.status === "paused" && (
                  <Button
                    size="sm"
                    loading={resumeMutation.isPending}
                    onClick={() => { setActionMessage(null); resumeMutation.mutate(); }}
                  >
                    Resume run
                  </Button>
                )}
              </div>
            )}
          {["draft", "pending_approval", "approved", "queued", "running", "cancelling"].includes(run.status) &&
            (user?.role === "admin" || user?.role === "analyst") && (
              <div className="space-y-2 border-t border-border pt-3">
                <label htmlFor="run-cancel-reason" className="block text-xs text-text-muted">Cancellation reason</label>
                <textarea
                  id="run-cancel-reason"
                  className="min-h-16 w-full rounded-md border border-border bg-surface px-3 py-2 text-xs text-text-primary"
                  minLength={10}
                  maxLength={1000}
                  value={cancelReason}
                  onChange={(event) => setCancelReason(event.target.value)}
                />
                <Button size="sm" variant="danger" loading={cancelMutation.isPending} disabled={cancelReason.trim().length < 10} onClick={() => cancelMutation.mutate()}>
                  Cancel run
                </Button>
              </div>
            )}
          {staleRecoveryAvailable && user?.role === "admin" && (
            <div className="space-y-2 border-t border-border pt-3">
              <p className="text-xs text-text-secondary">
                Recovery is available only after the run deadline plus 60 seconds. The API verifies
                that no matching task is active, reserved, or scheduled before marking it failed.
              </p>
              <label htmlFor="run-recovery-reason" className="block text-xs text-text-muted">
                Recovery reason
              </label>
              <textarea
                id="run-recovery-reason"
                className="min-h-16 w-full rounded-md border border-border bg-surface px-3 py-2 text-xs text-text-primary"
                minLength={10}
                maxLength={1000}
                value={recoveryReason}
                onChange={(event) => setRecoveryReason(event.target.value)}
              />
              <Button
                size="sm"
                variant="danger"
                loading={recoverMutation.isPending}
                disabled={recoveryReason.trim().length < 10}
                onClick={() => recoverMutation.mutate()}
              >
                Recover expired run
              </Button>
            </div>
          )}
          {(submitMutation.isError || approveMutation.isError || dispatchMutation.isError || cancelMutation.isError || recoverMutation.isError || pauseMutation.isError || resumeMutation.isError) && (
            <ErrorState
              title="Run Action Failed"
              message={
                (submitMutation.error || approveMutation.error || dispatchMutation.error || cancelMutation.error || recoverMutation.error || pauseMutation.error || resumeMutation.error) instanceof Error
                  ? ((submitMutation.error || approveMutation.error || dispatchMutation.error || cancelMutation.error || recoverMutation.error || pauseMutation.error || resumeMutation.error) as Error).message
                  : "Unable to update the run."
              }
            />
          )}
          {actionMessage && <p role="status" className="text-xs text-status-success">{actionMessage}</p>}
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Run Record</CardTitle></CardHeader>
        <CardContent className="grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
          <p><span className="text-text-muted">Run ID:</span> <span className="break-all font-mono">{run.id}</span></p>
          <p><span className="text-text-muted">Assessment:</span> {run.assessment_name}</p>
          <p><span className="text-text-muted">Target:</span> {run.target_name}</p>
          {run.target_hostname && (
            <p><span className="text-text-muted">Approved target hostname:</span> <span className="font-mono">{run.target_hostname}</span></p>
          )}
          <p><span className="text-text-muted">Revision:</span> {run.revision}</p>
          <p><span className="text-text-muted">Submitted by:</span> <span className="break-all font-mono">{run.submitted_by}</span></p>
          <p><span className="text-text-muted">Authorization ID:</span> <span className="break-all font-mono">{run.authorization_id ?? "None"}</span></p>
          <p><span className="text-text-muted">Scope Policy ID:</span> <span className="break-all font-mono">{run.scope_policy_id}</span></p>
          <p><span className="text-text-muted">Scope policy version:</span> v{run.scope_policy_version}</p>
          <p className="sm:col-span-2 lg:col-span-3"><span className="text-text-muted">Plan hash:</span> <span className="break-all font-mono">{run.plan_hash}</span></p>
          {run.selected_modules && run.selected_modules.length > 0 && (
            <div className="sm:col-span-2 lg:col-span-3 space-y-1">
              <p className="text-text-muted">Selected modules ({run.selected_modules.length}):</p>
              <ul className="flex flex-wrap gap-1.5">
                {run.selected_modules.map((modId) => {
                  const modMeta = UNIVERSAL_ASSESSMENT_MODULES.find((m) => m.id === modId);
                  return (
                    <li key={modId} className="rounded border border-border bg-surface px-2 py-0.5 text-text-primary">
                      {modMeta ? modMeta.label : modId}
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
          <p><span className="text-text-muted">Execution mode:</span> {label(run.execution_mode)}</p>
          <p><span className="text-text-muted">Adapter:</span> {run.adapter_id}</p>
          {run.execution_mode === "controlled_local" ? (
            <p><span className="text-text-muted">Local fixture:</span> {run.local_fixture_id}</p>
          ) : run.execution_mode === "synthetic" ? (
            <p><span className="text-text-muted">Synthetic fixture:</span> {run.synthetic_fixture_id}</p>
          ) : null}
          <p><span className="text-text-muted">Current attempt:</span> {run.current_attempt}</p>
          <p><span className="text-text-muted">Created:</span> {timestamp(run.created_at)}</p>
          <p><span className="text-text-muted">Updated:</span> {timestamp(run.updated_at)}</p>
          {lifecycleFields.map(([name, value]) => (
            <p key={name}><span className="text-text-muted">{name}:</span> {timestamp(value)}</p>
          ))}
          {run.cancel_reason && (
            <p><span className="text-text-muted">Cancellation reason:</span> {run.cancel_reason}</p>
          )}
          {run.failure_code && (
            <p><span className="text-text-muted">Failure code:</span> {run.failure_code}</p>
          )}
        </CardContent>
      </Card>
      {run.result_summary && (() => {
        const summary = run.result_summary as Record<string, unknown>;
        const actualRequestsMade = Number(summary.actual_requests_made ?? summary.request_count ?? 0);
        const successfulRequests = Number(summary.successful_requests ?? 0);
        const failedRequests = Number(summary.failed_requests ?? 0);
        const skippedRequests = Number(summary.skipped_requests ?? 0);
        const evidenceCounts = (summary.evidence_counts && typeof summary.evidence_counts === "object"
          ? summary.evidence_counts
          : {}) as Record<string, unknown>;
        const liveEvidenceCount = Number(
          summary.live_evidence_count ?? evidenceCounts.live_evidence ?? summary.live_evidence ?? 0,
        );
        const inferredFindingsCount = Number(
          summary.inferred_findings_count ?? evidenceCounts.inferred_findings ?? summary.inferred_findings ?? 0,
        );
        const fixtureOnlyChecksCount = Number(
          summary.fixture_only_checks_count ?? evidenceCounts.fixture_only_checks ?? summary.fixture_only_checks ?? 0,
        );
        const requestsExecuted = Array.isArray(summary.requests_executed)
          ? (summary.requests_executed as Array<Record<string, unknown>>)
          : [];

        return (
          <Card>
            <CardHeader><CardTitle>Execution Result & Provenance</CardTitle></CardHeader>
            <CardContent className="space-y-3">
              {actualRequestsMade === 0 && (
                <div className="rounded-md border border-border bg-surface/70 px-3 py-2 text-xs font-medium text-text-primary">
                  No live requests made
                </div>
              )}
              <div className="grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
                <p><span className="text-text-muted">Mode:</span> {String(summary.execution_mode ?? run.execution_mode)}</p>
                <p><span className="text-text-muted">Provenance:</span> {String(summary.provenance ?? "not recorded")}</p>
                <p><span className="text-text-muted">Network interaction:</span> {String(summary.network_interaction ?? false)}</p>
                <p><span className="text-text-muted">Actual requests made:</span> {actualRequestsMade}</p>
                <p><span className="text-text-muted">Successful requests:</span> {successfulRequests}</p>
                <p><span className="text-text-muted">Failed requests:</span> {failedRequests}</p>
                <p><span className="text-text-muted">Skipped requests:</span> {skippedRequests}</p>
                <p><span className="text-text-muted">Live evidence:</span> {liveEvidenceCount}</p>
                <p><span className="text-text-muted">Inferred findings:</span> {inferredFindingsCount}</p>
                <p><span className="text-text-muted">Fixture-only checks:</span> {fixtureOnlyChecksCount}</p>
              </div>
              {requestsExecuted.length > 0 && (
                <div className="overflow-x-auto rounded-md border border-border">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead className="border-b border-border bg-surface text-text-muted">
                      <tr>
                        <th className="px-3 py-2 font-medium">Method</th>
                        <th className="px-3 py-2 font-medium">URL</th>
                        <th className="px-3 py-2 font-medium">Status Code</th>
                        <th className="px-3 py-2 font-medium">Outcome</th>
                        <th className="px-3 py-2 font-medium">Reason</th>
                        <th className="px-3 py-2 font-medium">Elapsed (ms)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {requestsExecuted.map((req, index) => (
                        <tr key={`${String(req.url ?? index)}-${index}`}>
                          <td className="px-3 py-2 font-mono">{String(req.method ?? "—")}</td>
                          <td className="px-3 py-2 font-mono break-all">{String(req.url ?? "—")}</td>
                          <td className="px-3 py-2 font-mono">
                            {req.status_code !== undefined && req.status_code !== null ? String(req.status_code) : "—"}
                          </td>
                          <td className="px-3 py-2">{String(req.outcome ?? "—")}</td>
                          <td className="px-3 py-2 text-text-secondary">
                            {req.reason !== undefined && req.reason !== null && String(req.reason) !== ""
                              ? String(req.reason)
                              : "—"}
                          </td>
                          <td className="px-3 py-2 font-mono">
                            {req.elapsed_ms !== undefined && req.elapsed_ms !== null ? String(req.elapsed_ms) : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {Boolean(summary.checks && typeof summary.checks === "object") && (
                <div className="grid gap-2 rounded-md border border-border bg-surface/50 p-3 text-xs sm:grid-cols-2">
                  {Object.entries(summary.checks as Record<string, unknown>).map(([checkKey, checkVal]) => (
                    <div key={checkKey} className="space-y-0.5">
                      <span className="font-medium text-text-primary">{label(checkKey)}:</span>{" "}
                      <span className="font-mono text-text-secondary">
                        {typeof checkVal === "object" && checkVal !== null && "status" in checkVal
                          ? String((checkVal as { status: unknown }).status)
                          : Array.isArray(checkVal)
                            ? `${checkVal.length} item(s)`
                            : String(checkVal)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
              <pre className="max-h-96 overflow-auto rounded-md border border-border bg-surface p-3 text-xs text-text-secondary">
                {JSON.stringify(summary, null, 2)}
              </pre>
            </CardContent>
          </Card>
        );
      })()}
      <Card>
        <CardHeader><CardTitle>Dispatch Status</CardTitle></CardHeader>
        <CardContent><DispatchStatus runId={run.id} /></CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Run Events</CardTitle></CardHeader>
        <CardContent><EventTimeline runId={run.id} /></CardContent>
      </Card>
      {run.latest_approval && (
        <Card>
          <CardHeader><CardTitle>Latest Approval Record</CardTitle></CardHeader>
          <CardContent className="grid gap-3 text-xs sm:grid-cols-2">
            <p><span className="text-text-muted">Decision:</span> {label(run.latest_approval.decision)}</p>
            <p><span className="text-text-muted">Decision number:</span> {run.latest_approval.decision_number}</p>
            <p><span className="text-text-muted">Reviewed:</span> {timestamp(run.latest_approval.reviewed_at)}</p>
            <p><span className="text-text-muted">Valid until:</span> {timestamp(run.latest_approval.valid_until)}</p>
            <p className="sm:col-span-2"><span className="text-text-muted">Rationale:</span> {run.latest_approval.rationale}</p>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
