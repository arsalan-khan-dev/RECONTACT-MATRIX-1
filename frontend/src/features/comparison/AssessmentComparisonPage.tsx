import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { Button } from "../../components/ui/Button";
import { Select } from "../../components/ui/Select";
import { EmptyState, ErrorState } from "../../components/ui/States";
import { DataTable, type TableColumn } from "../../components/ui/DataTable";
import { apiClient } from "../../lib/apiClient";
import type { AssessmentComparisonRead } from "../../types/phase5";

export function AssessmentComparisonPage() {
  const [baseline, setBaseline] = useState("");
  const [current, setCurrent] = useState("");
  const [allowCrossTarget, setAllowCrossTarget] = useState(false);
  const [comparison, setComparison] = useState<AssessmentComparisonRead | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const assessmentsQuery = useQuery({
    queryKey: ["comparison-assessments"],
    queryFn: () => apiClient.listAssessments({ status: "completed", limit: 100 }),
  });
  const assessments = assessmentsQuery.data?.items ?? [];

  async function runComparison() {
    if (!baseline || !current) return;
    setBusy(true);
    setError(null);
    try {
      setComparison(await apiClient.compareAssessments({
        baseline_assessment_id: baseline,
        current_assessment_id: current,
        allow_cross_target: allowCrossTarget,
        persist: false,
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to compare assessments.");
    } finally {
      setBusy(false);
    }
  }

  const findingColumns: TableColumn<Record<string, unknown>>[] = [
    { key: "classification", header: "Classification", render: (row) => String(row.classification ?? "unmatched") },
    { key: "fingerprint", header: "Fingerprint", render: (row) => <span className="font-mono text-xs">{String(row.fingerprint ?? "—").slice(0, 16)}...</span> },
  ];
  return (
    <div className="space-y-6">
      <div><h1 className="text-lg font-semibold text-text-primary">Assessment Comparison</h1><p className="text-xs text-text-secondary">Compare exact immutable snapshots. Ambiguous matches remain unmatched.</p></div>
      {assessmentsQuery.isError ? <ErrorState message="Unable to load completed assessments" onRetry={() => assessmentsQuery.refetch()} /> : (
        <Card><CardHeader><CardTitle>Choose snapshots</CardTitle></CardHeader><CardContent className="grid gap-4 md:grid-cols-3">
          <Select value={baseline} onChange={(event) => setBaseline(event.target.value)}>
            <option value="">Baseline assessment</option>
            {assessments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </Select>
          <Select value={current} onChange={(event) => setCurrent(event.target.value)}>
            <option value="">Current assessment</option>
            {assessments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </Select>
          <label className="flex items-center gap-2 text-xs text-text-secondary"><input type="checkbox" checked={allowCrossTarget} onChange={(event) => setAllowCrossTarget(event.target.checked)} /> Allow cross-target comparison</label>
          <Button onClick={runComparison} disabled={!baseline || !current || busy} loading={busy}>Compare assessments</Button>
        </CardContent></Card>
      )}
      {error && <ErrorState title="Comparison unavailable" message={error} />}
      {!comparison ? <EmptyState title="No comparison" description="Choose two completed assessments to compare stored snapshots." /> : (
        <Card><CardHeader><CardTitle>Comparison result</CardTitle></CardHeader><CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {Object.entries(comparison.result_payload.summary).map(([key, value]) => (
              <div key={key} className="rounded border border-border p-3"><p className="text-xs capitalize text-text-secondary">{key.replaceAll("_", " ")}</p><p className="text-xl font-semibold">{value}</p></div>
            ))}
          </div>
          <DataTable columns={findingColumns} rows={comparison.result_payload.findings} rowKey={(row) => `${String(row.fingerprint ?? "finding")}-${String(row.classification ?? "unmatched")}`} />
          <p className="text-xs text-text-muted">{comparison.result_payload.limitations.join(" ")}</p>
        </CardContent></Card>
      )}
    </div>
  );
}
