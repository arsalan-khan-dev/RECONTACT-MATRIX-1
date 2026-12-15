import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useState } from "react";
import { ArrowLeft, FilePlus2, Pencil, Plus, Trash2 } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { ConfirmModal } from "../../components/ui/ConfirmModal";
import { DataTable, type TableColumn } from "../../components/ui/DataTable";
import { FormField, Input } from "../../components/ui/FormField";
import { Pagination } from "../../components/ui/Pagination";
import { PermissionDenied } from "../../components/ui/PermissionDenied";
import { Select } from "../../components/ui/Select";
import { ErrorState } from "../../components/ui/States";
import { ApiClientError, apiClient } from "../../lib/apiClient";
import {
  findingSeverityTone,
  findingStatusTone,
  riskPriorityTone,
} from "../../lib/statusBadges";
import { useAuth } from "../auth/AuthContext";
import { EvidenceFormModal, FindingFormModal } from "./FindingFormModal";
import { FindingIntelligencePanel } from "./FindingIntelligencePanel";
import type {
  EvidenceCreatePayload,
  EvidenceUpdatePayload,
  FindingCreatePayload,
  FindingEvidenceRead,
  FindingRead,
  FindingSeverity,
  FindingStatus,
} from "../../types/phase3";
import type { FindingScoreRead } from "../../types/phase4";

const PAGE_SIZE = 10;
const RiskDistributionCharts = lazy(() =>
  import("./RiskDistributionCharts").then((module) => ({
    default: module.RiskDistributionCharts,
  })),
);

function isForbidden(error: unknown): boolean {
  return error instanceof ApiClientError && error.status === 403;
}

function message(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

function RiskSummaryPanel({ assessmentId }: { assessmentId?: string }) {
  const riskQuery = useQuery({
    queryKey: ["risk-summary", { assessmentId }],
    queryFn: () => apiClient.getRiskSummary({ assessment_id: assessmentId }),
  });
  if (isForbidden(riskQuery.error)) {
    return <PermissionDenied message="Your role cannot view the risk summary." />;
  }
  if (riskQuery.isLoading) {
    return <div role="status" className="py-10 text-center text-sm text-text-secondary">Loading risk summary...</div>;
  }
  if (riskQuery.isError || !riskQuery.data) {
    return <ErrorState title="Risk Summary Unavailable" message={message(riskQuery.error, "Unable to load aggregate counts.")} onRetry={() => riskQuery.refetch()} />;
  }
  const risk = riskQuery.data;
  return (
    <Card>
      <CardHeader><CardTitle>Risk Summary (database aggregates)</CardTitle></CardHeader>
      <CardContent className="space-y-5">
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded border border-border bg-surface p-3">
            <p className="text-xs text-text-muted">Total findings</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">{risk.total_findings}</p>
          </div>
          <div className="rounded border border-border bg-surface p-3">
            <p className="text-xs text-text-muted">Evidence metadata</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">{risk.total_evidence}</p>
          </div>
          <div className="rounded border border-border bg-surface p-3">
            <p className="text-xs text-text-muted">Accepted risk</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">{risk.accepted_risk_count}</p>
          </div>
        </div>
        <Suspense fallback={<div role="status" className="py-8 text-center text-xs text-text-secondary">Loading risk charts...</div>}>
          <RiskDistributionCharts
            bySeverity={risk.by_severity}
            byStatus={risk.by_status}
            byPriority={risk.by_priority}
          />
        </Suspense>
      </CardContent>
    </Card>
  );
}

export function FindingsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();
  const canWrite = user?.role === "admin" || user?.role === "analyst";
  const initialAssessment = searchParams.get("assessment_id") ?? "";
  const [assessmentId, setAssessmentId] = useState(initialAssessment);
  const [severity, setSeverity] = useState<FindingSeverity | "">("");
  const [status, setStatus] = useState<FindingStatus | "">("");
  const [category, setCategory] = useState("");
  const [offset, setOffset] = useState(0);
  const [formOpen, setFormOpen] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);

  const assessmentsQuery = useQuery({
    queryKey: ["assessment-options"],
    queryFn: () => apiClient.listAssessments({ limit: 100 }),
  });
  const assessments = assessmentsQuery.data?.items ?? [];
  const eligibleAssessments = assessments.filter(
    (assessment) => !["completed", "cancelled"].includes(assessment.status),
  );
  const findingsQuery = useQuery({
    queryKey: ["findings", { assessmentId, severity, status, category, offset }],
    queryFn: () =>
      apiClient.listFindings({
        assessment_id: assessmentId || undefined,
        severity: severity || undefined,
        status: status || undefined,
        category: category.trim() || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
  });
  const invalidate = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["findings"] }),
      queryClient.invalidateQueries({ queryKey: ["risk-summary"] }),
      queryClient.invalidateQueries({ queryKey: ["assessment-summary"] }),
    ]);
  };
  const createMutation = useMutation({
    mutationFn: ({ assessment, payload }: { assessment: string; payload: FindingCreatePayload }) =>
      apiClient.createFinding(assessment, payload),
    onSuccess: invalidate,
    onError: setActionError,
  });

  const columns: TableColumn<FindingRead>[] = [
    {
      key: "title",
      header: "Finding",
      render: (row) => (
        <Link to={`/findings/${row.id}`} className="font-medium text-brand hover:underline">
          {row.title}
        </Link>
      ),
    },
    { key: "category", header: "Category", render: (row) => <span className="text-xs">{row.category}</span> },
    {
      key: "origin",
      header: "Provenance",
      render: (row) => (
        <div className="space-y-1">
          <Badge>{row.origin?.replaceAll("_", " ") ?? "synthetic fixture"}</Badge>
          <Badge tone="info">{row.execution_mode.replaceAll("_", " ")}</Badge>
          {row.source_profile_id && row.source_fixture_id && (
            <span className="block font-mono text-[10px] text-text-muted">
              {row.source_profile_id} / {row.source_fixture_id}
            </span>
          )}
        </div>
      ),
    },
    {
      key: "severity",
      header: "Severity",
      render: (row) => <Badge tone={findingSeverityTone(row.severity)} className="uppercase">{row.severity}</Badge>,
    },
    {
      key: "priority",
      header: "Priority",
      render: (row) => <Badge tone={riskPriorityTone(row.risk_priority)} className="uppercase">{row.risk_priority}</Badge>,
    },
    {
      key: "status",
      header: "Status",
      render: (row) => <Badge tone={findingStatusTone(row.status)} className="uppercase">{row.status.replace("_", " ")}</Badge>,
    },
    {
      key: "risk_score",
      header: "Risk score",
      render: (row) => <span className="font-mono text-xs">{row.risk_score ?? "—"}</span>,
    },
    {
      key: "assessment",
      header: "Assessment",
      render: (row) => (
        <Link to={`/assessments/${row.assessment_id}`} className="font-mono text-xs text-brand hover:underline">
          {row.assessment_id.slice(0, 8)}
        </Link>
      ),
    },
  ];

  if (isForbidden(findingsQuery.error)) {
    return <PermissionDenied message="Your role cannot view finding records." />;
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-text-primary">Findings</h1>
          <p className="text-xs text-text-secondary">Finding provenance, metadata, remediation guidance, and risk acceptance.</p>
        </div>
        {canWrite ? (
          <Button size="sm" disabled={eligibleAssessments.length === 0} onClick={() => setFormOpen(true)}>
            <Plus className="h-3.5 w-3.5" aria-hidden="true" /> Add Synthetic Finding
          </Button>
        ) : <Badge>Read-Only (Viewer)</Badge>}
      </div>
      <p className="rounded-lg border border-border bg-surface px-4 py-3 text-xs text-text-secondary">
        Records may be synthetic or sanitized authorized imports, with provenance kept distinct.
        This application does not scan targets or accept credentials, personal data, exploit payloads,
        binary uploads, or raw request/response data.
      </p>
      {actionError ? (
        (isForbidden(actionError) ? <PermissionDenied message="Your role is not permitted to create findings." /> : (
          <ErrorState title="Finding Action Failed" message={message(actionError, "Request failed.")} />
        ))
      ) : null}
      <RiskSummaryPanel assessmentId={assessmentId || undefined} />
      <Card>
        <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Select aria-label="Filter findings by assessment" value={assessmentId} onChange={(event) => { setAssessmentId(event.target.value); setOffset(0); }}>
            <option value="">All assessments</option>
            {assessments.map((assessment) => <option key={assessment.id} value={assessment.id}>{assessment.name}</option>)}
          </Select>
          <Select aria-label="Filter findings by severity" value={severity} onChange={(event) => { setSeverity(event.target.value as FindingSeverity | ""); setOffset(0); }}>
            <option value="">All severities</option>
            {["critical", "high", "medium", "low", "info"].map((item) => <option key={item} value={item}>{item}</option>)}
          </Select>
          <Select aria-label="Filter findings by status" value={status} onChange={(event) => { setStatus(event.target.value as FindingStatus | ""); setOffset(0); }}>
            <option value="">All statuses</option>
            {["open", "triaged", "remediated", "false_positive", "accepted_risk"].map((item) => <option key={item} value={item}>{item.replace("_", " ")}</option>)}
          </Select>
          <Input aria-label="Filter findings by category" placeholder="Category" value={category} onChange={(event) => { setCategory(event.target.value); setOffset(0); }} />
        </CardContent>
      </Card>
      <div className="rounded-lg border border-border bg-card">
        <DataTable
          columns={columns}
          rows={findingsQuery.data?.items ?? []}
          rowKey={(row) => row.id}
          isLoading={findingsQuery.isLoading}
          error={findingsQuery.isError ? message(findingsQuery.error, "Unable to load findings.") : null}
          onRetry={() => findingsQuery.refetch()}
          emptyTitle="No findings found"
          emptyDescription="Adjust filters or add a synthetic finding to an eligible assessment."
        />
        {findingsQuery.data && (
          <Pagination total={findingsQuery.data.total} limit={findingsQuery.data.limit} offset={findingsQuery.data.offset} onPageChange={setOffset} />
        )}
      </div>
      <FindingFormModal
        open={formOpen}
        mode="create"
        assessments={eligibleAssessments}
        isAdmin={user?.role === "admin"}
        onClose={() => setFormOpen(false)}
        onSubmit={async (payload, selectedAssessment) => {
          setActionError(null);
          await createMutation.mutateAsync({
            assessment: selectedAssessment ?? "",
            payload: payload as FindingCreatePayload,
          });
          setFormOpen(false);
        }}
      />
    </div>
  );
}

const TRANSITIONS: Record<FindingStatus, FindingStatus[]> = {
  open: ["triaged"],
  triaged: ["remediated", "false_positive", "accepted_risk"],
  remediated: ["open"],
  false_positive: ["open"],
  accepted_risk: [],
};

function EvidenceCard({
  item,
  canWrite,
  onEdit,
  onDelete,
}: {
  item: FindingEvidenceRead;
  canWrite: boolean;
  onEdit: () => void;
  onDelete: () => void;
}) {
  return (
    <div className="rounded border border-border bg-surface p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs font-semibold">{item.evidence_reference}</span>
            <Badge>{item.evidence_type.replaceAll("_", " ")}</Badge>
            <Badge>{item.origin?.replaceAll("_", " ") ?? "synthetic fixture"}</Badge>
            <Badge tone="info">{item.execution_mode.replaceAll("_", " ")}</Badge>
            <Badge tone="info">{item.provenance.replaceAll("_", " ")}</Badge>
          </div>
          <p className="mt-2 text-xs text-text-secondary">{item.description}</p>
          {(item.check_id || item.affected_url || item.observed_at) && (
            <p className="mt-2 break-all text-[10px] text-text-muted">
              {item.check_id ? `Check ${item.check_id}${item.check_version ? ` v${item.check_version}` : ""}` : "Check metadata unavailable"}
              {item.affected_url ? ` · ${item.affected_url}` : ""}
              {item.observed_at ? ` · ${new Date(item.observed_at).toLocaleString()}` : ""}
            </p>
          )}
          {item.integrity_hash && (
            <p className="mt-2 break-all font-mono text-[10px] text-text-muted">SHA-256 {item.integrity_hash}</p>
          )}
        </div>
        {canWrite && item.execution_mode === "synthetic" && (
          <div className="flex gap-1">
            <Button variant="secondary" size="sm" onClick={onEdit} aria-label={`Edit evidence ${item.evidence_reference}`}>
              <Pencil className="h-3 w-3" aria-hidden="true" />
            </Button>
            <Button variant="danger" size="sm" onClick={onDelete} aria-label={`Delete evidence ${item.evidence_reference}`}>
              <Trash2 className="h-3 w-3" aria-hidden="true" />
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

export function FindingDetailPage() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canWrite = user?.role === "admin" || user?.role === "analyst";
  const isAdmin = user?.role === "admin";
  const [editOpen, setEditOpen] = useState(false);
  const [evidenceOpen, setEvidenceOpen] = useState(false);
  const [editingEvidence, setEditingEvidence] = useState<FindingEvidenceRead | null>(null);
  const [pendingDelete, setPendingDelete] = useState<FindingEvidenceRead | null>(null);
  const [nextStatus, setNextStatus] = useState<FindingStatus | "">("");
  const [rationale, setRationale] = useState("");
  const [actionError, setActionError] = useState<unknown>(null);

  const detailQuery = useQuery({
    queryKey: ["finding", id],
    queryFn: () => apiClient.getFinding(id),
    enabled: Boolean(id),
  });
  const scoresQuery = useQuery({
    queryKey: ["finding-scores", id],
    queryFn: () => apiClient.getFindingScores(id),
    enabled: Boolean(id),
  });
  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["finding", id] }),
      queryClient.invalidateQueries({ queryKey: ["findings"] }),
      queryClient.invalidateQueries({ queryKey: ["risk-summary"] }),
      queryClient.invalidateQueries({ queryKey: ["assessment-summary"] }),
    ]);
  };
  const updateMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) => apiClient.updateFinding(id, payload),
    onSuccess: async () => { setEditOpen(false); await refresh(); },
    onError: setActionError,
  });
  const statusMutation = useMutation({
    mutationFn: () => {
      if (!nextStatus) throw new Error("Choose a valid status transition.");
      return apiClient.updateFindingStatus(id, {
        status: nextStatus,
        ...(nextStatus === "accepted_risk" ? { risk_rationale: rationale.trim() } : {}),
      });
    },
    onSuccess: async () => { setNextStatus(""); setRationale(""); await refresh(); },
    onError: setActionError,
  });
  const createEvidenceMutation = useMutation({
    mutationFn: (payload: EvidenceCreatePayload) => apiClient.createFindingEvidence(id, payload),
    onSuccess: async () => { setEvidenceOpen(false); await refresh(); },
    onError: setActionError,
  });
  const updateEvidenceMutation = useMutation({
    mutationFn: ({ evidenceId, payload }: { evidenceId: string; payload: EvidenceUpdatePayload }) =>
      apiClient.updateFindingEvidence(evidenceId, payload),
    onSuccess: async () => { setEvidenceOpen(false); setEditingEvidence(null); await refresh(); },
    onError: setActionError,
  });
  const deleteEvidenceMutation = useMutation({
    mutationFn: (evidenceId: string) => apiClient.deleteFindingEvidence(evidenceId),
    onSuccess: async () => { setPendingDelete(null); await refresh(); },
    onError: setActionError,
  });

  if (detailQuery.isLoading) {
    return <div role="status" className="py-10 text-center text-sm text-text-secondary">Loading finding...</div>;
  }
  if (isForbidden(detailQuery.error)) {
    return <PermissionDenied message="Your role cannot view finding details." />;
  }
  if (detailQuery.isError || !detailQuery.data) {
    return <ErrorState title="Finding Unavailable" message={message(detailQuery.error, "Finding could not be loaded.")} onRetry={() => detailQuery.refetch()} />;
  }

  const finding = detailQuery.data;
  const latestScore = scoresQuery.data?.[0] as (FindingScoreRead & { calculator_version?: string }) | undefined;
  const validTransitions = TRANSITIONS[finding.status].filter((candidate) => candidate !== "accepted_risk" || isAdmin);
  const actionErrorView = actionError ? (
    isForbidden(actionError) ? <PermissionDenied message="Your role is not permitted to perform this finding or evidence action." /> : (
      <ErrorState title="Finding Action Failed" message={message(actionError, "Request failed.")} />
    )
  ) : null;

  return (
    <div className="space-y-5">
      <Link to={`/findings?assessment_id=${finding.assessment_id}`} className="inline-flex items-center gap-2 text-xs text-brand hover:underline">
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> Findings
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-lg font-semibold text-text-primary">{finding.title}</h1>
            <Badge tone={findingSeverityTone(finding.severity)} className="uppercase">{finding.severity}</Badge>
            <Badge tone={riskPriorityTone(finding.risk_priority)} className="uppercase">{finding.risk_priority}</Badge>
            <Badge tone={findingStatusTone(finding.status)}>{finding.status.replace("_", " ")}</Badge>
            <Badge>{finding.origin?.replaceAll("_", " ") ?? "synthetic fixture"}</Badge>
            <Badge tone="info">{finding.execution_mode.replaceAll("_", " ")}</Badge>
          </div>
          <p className="mt-1 text-xs text-text-secondary">{finding.category} · component: {finding.affected_component}</p>
        </div>
        {canWrite && (
          <Button size="sm" variant="secondary" onClick={() => setEditOpen(true)}>
            <Pencil className="h-3.5 w-3.5" aria-hidden="true" /> Edit metadata
          </Button>
        )}
      </div>
      {actionErrorView}
      <Card>
        <CardHeader><CardTitle>Finding Details</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 text-xs sm:grid-cols-3">
            <p><span className="text-text-muted">Assessment:</span> <Link className="text-brand hover:underline" to={`/assessments/${finding.assessment_id}`}>{finding.assessment_id}</Link></p>
            <p><span className="text-text-muted">Risk score (recorded):</span> {finding.risk_score ?? "Not provided"}</p>
            <p><span className="text-text-muted">Reviewed:</span> {finding.reviewed_at ? new Date(finding.reviewed_at).toLocaleString() : "—"}</p>
          </div>
          {latestScore && (
            <div className="grid gap-3 text-xs sm:grid-cols-3">
              <p><span className="text-text-muted">Latest CVSS:</span> {latestScore.cvss_version} · {latestScore.cvss_score} ({latestScore.cvss_severity})</p>
              <p><span className="text-text-muted">Confidence:</span> {latestScore.confidence ?? "—"}</p>
              <p><span className="text-text-muted">Calculator version:</span> <code>{latestScore.calculator_version ?? "—"}</code></p>
            </div>
          )}
          {finding.source_profile_id && finding.source_fixture_id && (
            <div className="grid gap-3 text-xs sm:grid-cols-3">
              <p><span className="text-text-muted">Source profile:</span> <code>{finding.source_profile_id}</code></p>
              <p><span className="text-text-muted">Fixture:</span> <code>{finding.source_fixture_id}</code></p>
              <p><span className="text-text-muted">Fixture version:</span> {finding.source_fixture_version ?? "—"}</p>
            </div>
          )}
          {(finding.check_id || finding.affected_url || finding.observed_at) && (
            <div className="grid gap-3 text-xs sm:grid-cols-3">
              <p><span className="text-text-muted">Check:</span> <code>{finding.check_id ?? "—"} {finding.check_version ? `v${finding.check_version}` : ""}</code></p>
              <p><span className="text-text-muted">Affected URL:</span> <code className="break-all">{finding.affected_url ?? "—"}</code></p>
              <p><span className="text-text-muted">Observed:</span> {finding.observed_at ? new Date(finding.observed_at).toLocaleString() : "—"}</p>
            </div>
          )}
          <div><h2 className="mb-1 text-xs font-medium text-text-muted">Description</h2><p className="whitespace-pre-wrap text-sm text-text-primary">{finding.description}</p></div>
          <div><h2 className="mb-1 text-xs font-medium text-text-muted">Remediation guidance</h2><p className="whitespace-pre-wrap text-sm text-text-primary">{finding.remediation_guidance}</p></div>
          {finding.risk_rationale && (
            <div><h2 className="mb-1 text-xs font-medium text-text-muted">Risk acceptance rationale</h2><p className="whitespace-pre-wrap text-sm text-text-primary">{finding.risk_rationale}</p></div>
          )}
        </CardContent>
      </Card>
      <FindingIntelligencePanel findingId={finding.id} />
      {canWrite && validTransitions.length > 0 && (
        <Card>
          <CardHeader><CardTitle>Status Transition</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap items-end gap-3">
              <div className="w-full max-w-xs">
                <FormField id="finding-next-status" label="Next status">
                  <Select id="finding-next-status" value={nextStatus} onChange={(event) => setNextStatus(event.target.value as FindingStatus | "")}>
                    <option value="">Choose transition</option>
                    {validTransitions.map((transition) => <option key={transition} value={transition}>{transition.replace("_", " ")}</option>)}
                  </Select>
                </FormField>
              </div>
              <Button size="sm" loading={statusMutation.isPending} disabled={!nextStatus || (nextStatus === "accepted_risk" && rationale.trim().length < 10)} onClick={() => statusMutation.mutate()}>
                Update status
              </Button>
            </div>
            {nextStatus === "accepted_risk" && isAdmin && (
              <FormField id="risk-rationale" label="Risk acceptance rationale (minimum 10 characters)">
                <textarea id="risk-rationale" minLength={10} maxLength={2000} required value={rationale} onChange={(event) => setRationale(event.target.value)} className="min-h-20 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text-primary" />
              </FormField>
            )}
            {finding.status === "accepted_risk" && <p className="text-xs text-text-muted">Accepted risk is terminal and cannot be reopened.</p>}
          </CardContent>
        </Card>
      )}
      {!canWrite && <Badge>Read-Only (Viewer)</Badge>}
      <Card>
        <CardHeader>
          <CardTitle>Evidence Metadata ({finding.evidence_items.length})</CardTitle>
          {canWrite && finding.execution_mode === "synthetic" && <Button size="sm" onClick={() => { setEditingEvidence(null); setEvidenceOpen(true); }}><FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" /> Add Metadata</Button>}
        </CardHeader>
        <CardContent className="space-y-3">
          {finding.evidence_items.length === 0 ? (
            <p className="text-xs text-text-secondary">No evidence metadata has been attached.</p>
          ) : finding.evidence_items.map((item) => (
            <EvidenceCard
              key={item.id}
              item={item}
              canWrite={canWrite && item.execution_mode === "synthetic"}
              onEdit={() => { setEditingEvidence(item); setEvidenceOpen(true); }}
              onDelete={() => setPendingDelete(item)}
            />
          ))}
        </CardContent>
      </Card>
      <FindingFormModal
        open={editOpen}
        mode="edit"
        finding={finding}
        isAdmin={isAdmin}
        onClose={() => setEditOpen(false)}
        onSubmit={async (payload) => {
          setActionError(null);
          await updateMutation.mutateAsync(payload as Record<string, unknown>);
        }}
      />
      <EvidenceFormModal
        open={evidenceOpen}
        evidence={editingEvidence}
        onClose={() => { setEvidenceOpen(false); setEditingEvidence(null); }}
        onSubmit={async (payload) => {
          setActionError(null);
          if (editingEvidence) {
            await updateEvidenceMutation.mutateAsync({
              evidenceId: editingEvidence.id,
              payload: payload as EvidenceUpdatePayload,
            });
          } else {
            await createEvidenceMutation.mutateAsync(payload as EvidenceCreatePayload);
          }
        }}
      />
      <ConfirmModal
        open={Boolean(pendingDelete)}
        title="Delete evidence metadata?"
        description={`Delete ${pendingDelete?.evidence_reference ?? "this evidence metadata"} from the finding? This cannot be undone.`}
        confirmLabel="Delete Metadata"
        variant="danger"
        onCancel={() => setPendingDelete(null)}
        onConfirm={() => { if (pendingDelete) deleteEvidenceMutation.mutate(pendingDelete.id); }}
      />
    </div>
  );
}
