import { useQuery } from "@tanstack/react-query";
import { Activity, Database, ShieldCheck } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "../../components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { DataTable, type TableColumn } from "../../components/ui/DataTable";
import { EmptyState, ErrorState, SkeletonBlock } from "../../components/ui/States";
import { apiClient } from "../../lib/apiClient";
import { useAuth } from "../auth/AuthContext";
import { NAVIGATION_ITEMS, type NavItem } from "../../app/navigation";
import type { RecentAssessmentRead, RecentFindingRead } from "../../types/phase5";

function DistributionChart({
  title,
  values,
  color,
}: {
  title: string;
  values: Record<string, number>;
  color: string;
}) {
  const data = Object.entries(values).map(([name, count]) => ({
    name: name.replaceAll("_", " "),
    count,
  }));
  return (
    <Card>
      <CardHeader><CardTitle>{title}</CardTitle></CardHeader>
      <CardContent>
        {data.length === 0 ? (
          <EmptyState title="No stored records" description="There is no data for this distribution." />
        ) : (
          <div role="img" aria-label={title} className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data}>
                <CartesianGrid stroke="#243042" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="name" tick={{ fill: "#94A3B8", fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fill: "#94A3B8", fontSize: 10 }} />
                <Tooltip contentStyle={{ backgroundColor: "#111923", borderColor: "#243042" }} />
                <Bar dataKey="count" fill={color} radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

const MODULE_COLUMNS: TableColumn<NavItem>[] = [
  { key: "label", header: "Module", render: (row) => <span className="font-medium">{row.label}</span> },
  { key: "area", header: "Area", render: (row) => row.group },
  { key: "phase", header: "Phase", render: (row) => row.phase },
  { key: "status", header: "Status", render: (row) => (
    <Badge tone={row.implemented ? "success" : "planned"}>{row.implemented ? "Active" : "Planned"}</Badge>
  ) },
];

export function DashboardPage() {
  const { user } = useAuth();
  const healthQuery = useQuery({
    queryKey: ["system-health"],
    queryFn: apiClient.getHealth,
  });
  const summaryQuery = useQuery({
    queryKey: ["phase5-dashboard-summary"],
    queryFn: () => apiClient.getDashboardSummary(),
  });
  const trendsQuery = useQuery({
    queryKey: ["phase5-dashboard-trends"],
    queryFn: () => apiClient.getDashboardTrends({ granularity: "month" }),
  });
  const assessmentsQuery = useQuery({
    queryKey: ["phase5-recent-assessments"],
    queryFn: () => apiClient.getRecentAssessments({ limit: 10 }),
  });
  const findingsQuery = useQuery({
    queryKey: ["phase5-recent-findings"],
    queryFn: () => apiClient.getRecentFindings({ limit: 10 }),
  });

  const assessmentColumns: TableColumn<RecentAssessmentRead>[] = [
    { key: "name", header: "Assessment", render: (row) => row.name },
    { key: "status", header: "Status", render: (row) => row.status.replaceAll("_", " ") },
    { key: "type", header: "Type", render: (row) => row.assessment_type },
    { key: "created", header: "Created", render: (row) => new Date(row.created_at).toLocaleString() },
  ];
  const findingColumns: TableColumn<RecentFindingRead>[] = [
    { key: "title", header: "Finding", render: (row) => row.title },
    { key: "severity", header: "Severity", render: (row) => <Badge tone={row.severity === "critical" || row.severity === "high" ? "critical" : "info"}>{row.severity}</Badge> },
    { key: "status", header: "Status", render: (row) => row.status.replaceAll("_", " ") },
    { key: "origin", header: "Origin", render: (row) => row.origin.replaceAll("_", " ") },
  ];

  if (summaryQuery.isError) {
    return <ErrorState message={summaryQuery.error instanceof Error ? summaryQuery.error.message : "Unable to load dashboard"} onRetry={() => summaryQuery.refetch()} />;
  }
  const summary = summaryQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-text-primary">Security Dashboard</h1>
          <p className="text-xs text-text-secondary">Stored assessment and finding data only.</p>
        </div>
        <Badge tone="info">{user?.role ?? "authenticated"}</Badge>
      </div>

      {summaryQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map((key) => <Card key={key}><CardContent><SkeletonBlock className="h-12 w-full" /></CardContent></Card>)}
        </div>
      ) : summary ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { label: "Assessments", value: summary.total_assessments, Icon: Activity },
              { label: "Findings", value: summary.total_findings, Icon: ShieldCheck },
              { label: "Evidence records", value: summary.total_evidence, Icon: Database },
              { label: "Accepted risk", value: summary.accepted_risk_count, Icon: ShieldCheck },
            ].map(({ label, value, Icon }) => (
              <Card key={label}>
                <CardContent className="flex items-center justify-between">
                  <div><p className="text-xs text-text-secondary">{label}</p><p className="mt-1 text-2xl font-semibold text-text-primary">{value}</p></div>
                  <Icon className="h-5 w-5 text-brand" aria-hidden="true" />
                </CardContent>
              </Card>
            ))}
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <DistributionChart title="Assessment status" values={summary.assessment_status_distribution} color="#60A5FA" />
            <DistributionChart title="Finding severity" values={summary.finding_severity_distribution} color="#F87171" />
            <DistributionChart title="CVSS distribution" values={summary.cvss_distribution} color="#A78BFA" />
            <DistributionChart title="Confidence distribution" values={summary.confidence_distribution} color="#34D399" />
          </div>

          <Card>
            <CardHeader><CardTitle>Remediation progress</CardTitle></CardHeader>
            <CardContent>
              <p className="mb-3 text-sm text-text-primary">
                {(summary.remediation_progress?.remediation_rate ?? 0)}% resolved
              </p>
              <DistributionChart title="Finding status" values={summary.finding_status_distribution} color="#60A5FA" />
            </CardContent>
          </Card>
        </>
      ) : null}

      <Card>
        <CardHeader><CardTitle>Stored activity trends</CardTitle></CardHeader>
        <CardContent>
          {trendsQuery.isLoading ? <SkeletonBlock className="h-56 w-full" /> : trendsQuery.data?.items.length ? (
            <div className="h-56" role="img" aria-label="Assessment and finding activity trends">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trendsQuery.data.items}>
                  <CartesianGrid stroke="#243042" strokeDasharray="3 3" />
                  <XAxis dataKey="period" tick={{ fill: "#94A3B8", fontSize: 10 }} />
                  <YAxis allowDecimals={false} tick={{ fill: "#94A3B8", fontSize: 10 }} />
                  <Tooltip contentStyle={{ backgroundColor: "#111923", borderColor: "#243042" }} />
                  <Line type="monotone" dataKey="total_assessments" stroke="#60A5FA" />
                  <Line type="monotone" dataKey="total_findings" stroke="#F87171" />
                  <Line type="monotone" dataKey="remediated_findings" stroke="#34D399" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : <EmptyState title="No activity trends" description="No stored assessment or finding activity matches this view." />}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Recent assessments</CardTitle></CardHeader>
          <CardContent className="p-0">
            <DataTable
              columns={assessmentColumns}
              rows={assessmentsQuery.data?.items ?? []}
              rowKey={(row) => row.id}
              isLoading={assessmentsQuery.isLoading}
              error={assessmentsQuery.isError ? "Unable to load recent assessments." : null}
              onRetry={() => assessmentsQuery.refetch()}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Recent findings</CardTitle></CardHeader>
          <CardContent className="p-0">
            <DataTable
              columns={findingColumns}
              rows={findingsQuery.data?.items ?? []}
              rowKey={(row) => row.id}
              isLoading={findingsQuery.isLoading}
              error={findingsQuery.isError ? "Unable to load recent findings." : null}
              onRetry={() => findingsQuery.refetch()}
            />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Architecture Module Readiness</CardTitle></CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={MODULE_COLUMNS}
            rows={NAVIGATION_ITEMS}
            rowKey={(row) => row.path}
            isLoading={healthQuery.isLoading}
            error={healthQuery.isError ? "Unable to load system health." : null}
            onRetry={() => healthQuery.refetch()}
          />
        </CardContent>
      </Card>
      <div className="grid gap-4 sm:grid-cols-3">
        {([
          ["API Service", healthQuery.data?.status],
          ["PostgreSQL", healthQuery.data?.checks.database],
          ["Redis Broker", healthQuery.data?.checks.redis],
        ] as const).map(([label, value]) => (
          <Card key={label}>
            <CardContent>
              <p className="text-xs text-text-secondary">{label}</p>
              <p className="mt-1 font-mono text-base font-semibold text-text-primary">{value ?? "unknown"}</p>
            </CardContent>
          </Card>
        ))}
        <Card>
          <CardContent>
            <p className="text-xs text-text-secondary">Authenticated Role</p>
            <p className="mt-1 font-mono text-base font-semibold uppercase text-text-primary">{user?.role ?? "unknown"}</p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
