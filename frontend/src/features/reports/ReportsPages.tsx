import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { Button } from "../../components/ui/Button";
import { Select } from "../../components/ui/Select";
import { DataTable, type TableColumn } from "../../components/ui/DataTable";
import { EmptyState, ErrorState, LoadingSpinner } from "../../components/ui/States";
import { PermissionDenied } from "../../components/ui/PermissionDenied";
import { Badge } from "../../components/ui/Badge";
import { ApiClientError, apiClient } from "../../lib/apiClient";
import { useAuth } from "../auth/AuthContext";
import type { ReportFormat, ReportRead, ReportType } from "../../types/phase5";

export function ReportsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [assessmentId, setAssessmentId] = useState("");
  const [reportType, setReportType] = useState<ReportType>("full");
  const [format, setFormat] = useState<ReportFormat>("pdf");
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const reportsQuery = useQuery({
    queryKey: ["reports"],
    queryFn: () => apiClient.listReports({ limit: 50 }),
  });
  const assessmentsQuery = useQuery({
    queryKey: ["report-assessments"],
    queryFn: () => apiClient.listAssessments({ status: "completed", limit: 100 }),
  });
  const createMutation = useMutation({
    mutationFn: () => apiClient.createAssessmentReport(assessmentId, { report_type: reportType, format }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["reports"] });
      setAssessmentId("");
      setActionMessage("Report generated successfully.");
    },
  });
  const retireMutation = useMutation({
    mutationFn: (reportId: string) => apiClient.retireReport(reportId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["reports"] });
      setActionMessage("Report retired successfully.");
    },
  });

  async function download(reportId: string, reportFormat: ReportFormat) {
    setDownloadError(null);
    try {
      const blob = await apiClient.downloadReport(reportId, reportFormat);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `report-${reportId}.${reportFormat}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch (error) {
      setDownloadError(error instanceof Error ? error.message : "Unable to download report.");
    }
  }

  const canGenerate = user?.role === "admin" || user?.role === "analyst";
  const columns: TableColumn<ReportRead>[] = [
    { key: "type", header: "Type", render: (row) => row.report_type },
    { key: "format", header: "Format", render: (row) => <Badge tone="info">{row.format}</Badge> },
    { key: "status", header: "Status", render: (row) => <Badge tone={row.status === "completed" ? "success" : row.status === "failed" ? "critical" : "warning"}>{row.status}</Badge> },
    { key: "created", header: "Created", render: (row) => new Date(row.created_at).toLocaleString() },
    { key: "actions", header: "Actions", render: (row) => (
      <div className="flex gap-2">
        {row.status === "completed" && <Button size="sm" variant="secondary" onClick={() => download(row.id, row.format)}>Download</Button>}
        {user?.role === "admin" && <Button size="sm" variant="danger" loading={retireMutation.isPending && retireMutation.variables === row.id} onClick={() => { setActionMessage(null); retireMutation.mutate(row.id); }}>Retire</Button>}
        <Link className="text-xs text-brand" to={`/reports/${row.id}`}>Details</Link>
      </div>
    ) },
  ];
  return (
    <div className="space-y-6">
      <div><h1 className="text-lg font-semibold text-text-primary">Security Reports</h1><p className="text-xs text-text-secondary">Reports use immutable completed-assessment snapshots and never initiate target activity.</p></div>
      {canGenerate ? (
        <Card><CardHeader><CardTitle>Generate report</CardTitle></CardHeader><CardContent className="space-y-4">
          {assessmentsQuery.isLoading ? <LoadingSpinner label="Loading completed assessments..." /> : (
            <div className="grid gap-4 md:grid-cols-4">
              <Select aria-label="Completed assessment" value={assessmentId} onChange={(event) => setAssessmentId(event.target.value)} disabled={assessmentsQuery.isError || assessmentsQuery.data?.items.length === 0}>
                <option value="">Completed assessment</option>
                {(assessmentsQuery.data?.items ?? []).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </Select>
              <Select aria-label="Report type" value={reportType} onChange={(event) => setReportType(event.target.value as ReportType)}>
                <option value="technical">Technical</option><option value="executive">Executive</option><option value="remediation">Remediation</option><option value="full">Full</option>
              </Select>
              <Select aria-label="Report format" value={format} onChange={(event) => setFormat(event.target.value as ReportFormat)}>
                <option value="pdf">PDF</option><option value="html">HTML</option><option value="json">JSON</option><option value="markdown">Markdown</option>
              </Select>
              <Button onClick={() => { setActionMessage(null); createMutation.mutate(); }} disabled={!assessmentId || assessmentsQuery.isLoading || assessmentsQuery.isError} loading={createMutation.isPending}>Generate snapshot-bound report</Button>
            </div>
          )}
          {assessmentsQuery.isSuccess && assessmentsQuery.data.items.length === 0 && <EmptyState title="No completed assessments" description="Complete an assessment before generating a snapshot-bound report." />}
        </CardContent></Card>
      ) : (
        <PermissionDenied message="Viewer accounts can view and download reports but cannot generate or retire them." />
      )}
      {actionMessage && <p role="status" className="text-xs text-status-success">{actionMessage}</p>}
      {createMutation.isError && <ErrorState title="Report generation failed" message={createMutation.error instanceof Error ? createMutation.error.message : "Unable to generate report"} />}
      {retireMutation.isError && <ErrorState title="Report retirement failed" message={retireMutation.error instanceof Error ? retireMutation.error.message : "Unable to retire report"} />}
      {downloadError && <ErrorState title="Report download failed" message={downloadError} />}
      {assessmentsQuery.isError && <ErrorState title="Assessments unavailable" message={assessmentsQuery.error instanceof Error ? assessmentsQuery.error.message : "Unable to load completed assessments"} onRetry={() => assessmentsQuery.refetch()} />}
      {reportsQuery.isError ? <ErrorState message={reportsQuery.error instanceof Error ? reportsQuery.error.message : "Unable to load reports"} onRetry={() => reportsQuery.refetch()} /> : (
        <Card><CardHeader><CardTitle>Report records</CardTitle></CardHeader><CardContent className="p-0">
          <DataTable
            columns={columns}
            rows={reportsQuery.data?.items ?? []}
            rowKey={(row) => row.id}
            isLoading={reportsQuery.isLoading}
            emptyTitle="No reports"
            emptyDescription="No generated reports are available."
          />
        </CardContent></Card>
      )}
    </div>
  );
}

export function ReportDetailPage() {
  const { id = "" } = useParams();
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [isDownloading, setIsDownloading] = useState(false);
  const reportQuery = useQuery({
    queryKey: ["report-detail", id],
    queryFn: () => apiClient.getReport(id),
    enabled: Boolean(id),
  });
  if (reportQuery.isError) {
    const forbidden = reportQuery.error instanceof ApiClientError && reportQuery.error.status === 403;
    return forbidden
      ? <PermissionDenied message="You cannot access this report." />
      : <ErrorState message={reportQuery.error instanceof Error ? reportQuery.error.message : "Unable to load report"} onRetry={() => reportQuery.refetch()} />;
  }
  const report = reportQuery.data;
  if (!report) return <LoadingSpinner label="Loading report..." />;
  const reportToDownload = report;
  async function download() {
    setIsDownloading(true);
    setDownloadError(null);
    try {
      const blob = await apiClient.downloadReport(reportToDownload.id, reportToDownload.format);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `report-${reportToDownload.id}.${reportToDownload.format}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch (error) {
      setDownloadError(error instanceof Error ? error.message : "Unable to download report.");
    } finally {
      setIsDownloading(false);
    }
  }
  return (
    <div className="space-y-6">
      <div><h1 className="text-lg font-semibold text-text-primary">Report Details</h1><p className="text-xs text-text-secondary">This report is bound to an immutable assessment snapshot.</p></div>
      <Card><CardHeader><CardTitle>{report.report_type} report</CardTitle><Badge tone={report.status === "completed" ? "success" : "warning"}>{report.status}</Badge></CardHeader><CardContent className="space-y-2 text-xs text-text-secondary">
        <p>Snapshot: <span className="font-mono">{report.snapshot_id}</span></p>
        <p>Format: {report.format}</p>
        <p>Template: {report.template_version}</p>
        <p>Payload hash: <span className="font-mono">{report.canonical_payload_hash}</span></p>
        {report.expires_at && <p>Expires: {new Date(report.expires_at).toLocaleString()}</p>}
        {report.status === "completed" && <Button size="sm" loading={isDownloading} onClick={download}>Download report</Button>}
        {report.status !== "completed" && <p role="status">This report is not ready to download.</p>}
        {downloadError && <ErrorState title="Report download failed" message={downloadError} onRetry={download} />}
      </CardContent></Card>
    </div>
  );
}
