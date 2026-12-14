import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { DataTable, type TableColumn } from "../../components/ui/DataTable";
import { ErrorState, EmptyState } from "../../components/ui/States";
import { Badge } from "../../components/ui/Badge";
import { PermissionDenied } from "../../components/ui/PermissionDenied";
import { ApiClientError, apiClient } from "../../lib/apiClient";
import type { AssessmentHistoryRead, AssessmentSnapshotRead } from "../../types/phase5";

export function AssessmentHistoryPage() {
  const historyQuery = useQuery({
    queryKey: ["assessment-history"],
    queryFn: () => apiClient.listAssessmentHistory({ limit: 50 }),
  });
  const columns: TableColumn<AssessmentHistoryRead>[] = [
    { key: "name", header: "Assessment", render: (row) => <Link className="text-brand" to={`/assessment-history/${row.id}`}>{row.name}</Link> },
    { key: "target", header: "Target", render: (row) => row.target_name },
    { key: "status", header: "Status", render: (row) => <Badge tone={row.status === "completed" ? "success" : "neutral"}>{row.status.replaceAll("_", " ")}</Badge> },
    { key: "completed", header: "Completed", render: (row) => row.completed_at ? new Date(row.completed_at).toLocaleString() : "—" },
    { key: "snapshots", header: "Snapshots", render: (row) => row.snapshot_count },
  ];
  return (
    <div className="space-y-6">
      <div><h1 className="text-lg font-semibold text-text-primary">Assessment History</h1><p className="text-xs text-text-secondary">Immutable snapshots and stored lifecycle history.</p></div>
      {historyQuery.isError ? (
        <ErrorState message={historyQuery.error instanceof Error ? historyQuery.error.message : "Unable to load history"} onRetry={() => historyQuery.refetch()} />
      ) : (
        <Card><CardHeader><CardTitle>Recorded assessments</CardTitle></CardHeader><CardContent className="p-0">
          <DataTable
            columns={columns}
            rows={historyQuery.data?.items ?? []}
            rowKey={(row) => row.id}
            isLoading={historyQuery.isLoading}
            emptyTitle="No assessment history"
            emptyDescription="No stored assessments are available."
          />
        </CardContent></Card>
      )}
    </div>
  );
}

export function AssessmentHistoryDetailPage() {
  const { id = "" } = useParams();
  const detailQuery = useQuery({
    queryKey: ["assessment-history-detail", id],
    queryFn: () => apiClient.getAssessmentHistory(id),
    enabled: Boolean(id),
  });
  const snapshotsQuery = useQuery({
    queryKey: ["assessment-snapshots", id],
    queryFn: () => apiClient.listAssessmentSnapshots(id),
    enabled: Boolean(id),
  });
  const snapshotColumns: TableColumn<AssessmentSnapshotRead>[] = [
    { key: "version", header: "Version", render: (row) => row.snapshot_version },
    { key: "captured", header: "Captured", render: (row) => new Date(row.captured_at).toLocaleString() },
    { key: "status", header: "Status", render: (row) => row.assessment_status },
    { key: "hash", header: "Source hash", render: (row) => <span className="font-mono text-xs">{row.source_hash.slice(0, 16)}...</span> },
  ];
  if (detailQuery.isError) {
    if (detailQuery.error instanceof ApiClientError && detailQuery.error.status === 403) {
      return <PermissionDenied message="You do not have permission to view this assessment history." />;
    }
    return <ErrorState message={detailQuery.error instanceof Error ? detailQuery.error.message : "Unable to load assessment history"} onRetry={() => detailQuery.refetch()} />;
  }
  const assessment = detailQuery.data?.assessment as Record<string, unknown> | undefined;
  const timeline = (detailQuery.data?.timeline as Array<Record<string, unknown>> | undefined) ?? [];
  return (
    <div className="space-y-6">
      <div><h1 className="text-lg font-semibold text-text-primary">{String(assessment?.name ?? "Assessment History")}</h1><p className="text-xs text-text-secondary">Snapshot data is append-only; current mutations do not alter history.</p></div>
      {detailQuery.isLoading ? <div role="status">Loading history...</div> : (
        <Card><CardHeader><CardTitle>Lifecycle and snapshots</CardTitle></CardHeader><CardContent>
          {timeline.length === 0 ? <EmptyState title="No snapshots" description="This assessment has no immutable snapshot." /> : (
            <ul className="space-y-2">{timeline.map((item) => <li key={String(item.snapshot_id)} className="rounded border border-border p-3 text-xs text-text-secondary"><span className="font-medium text-text-primary">{String(item.status)}</span> — {new Date(String(item.captured_at)).toLocaleString()}</li>)}</ul>
          )}
        </CardContent></Card>
      )}
      <Card><CardHeader><CardTitle>Snapshot versions</CardTitle></CardHeader><CardContent className="p-0">
        {snapshotsQuery.isError ? (
          <ErrorState
            title="Snapshots Unavailable"
            message={snapshotsQuery.error instanceof Error ? snapshotsQuery.error.message : "Unable to load snapshots"}
            onRetry={() => snapshotsQuery.refetch()}
          />
        ) : (
          <DataTable
            columns={snapshotColumns}
            rows={snapshotsQuery.data ?? []}
            rowKey={(row) => row.id}
            isLoading={snapshotsQuery.isLoading}
            emptyTitle="No snapshots"
            emptyDescription="No immutable snapshots have been captured."
          />
        )}
      </CardContent></Card>
    </div>
  );
}
