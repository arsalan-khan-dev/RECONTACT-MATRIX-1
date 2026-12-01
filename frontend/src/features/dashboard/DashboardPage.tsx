import { useQuery } from "@tanstack/react-query";
import { Activity, Database, Server, ShieldCheck } from "lucide-react";
import { Badge } from "../../components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { DataTable, type TableColumn } from "../../components/ui/DataTable";
import { ErrorState, SkeletonBlock } from "../../components/ui/States";
import { NAVIGATION_ITEMS, type NavItem } from "../../app/navigation";
import { apiClient } from "../../lib/apiClient";
import { useAuth } from "../auth/AuthContext";

const MODULE_COLUMNS: TableColumn<NavItem>[] = [
  {
    key: "label",
    header: "Module",
    render: (row) => <span className="font-medium text-text-primary">{row.label}</span>,
  },
  {
    key: "group",
    header: "Area",
    render: (row) => <span className="text-xs text-text-secondary">{row.group}</span>,
  },
  {
    key: "phase",
    header: "Target Phase",
    render: (row) => <span className="font-mono text-xs text-text-secondary">{row.phase}</span>,
  },
  {
    key: "status",
    header: "Status",
    render: (row) =>
      row.implemented ? (
        <Badge tone="success">Active</Badge>
      ) : (
        <Badge tone="planned">Planned</Badge>
      ),
  },
  {
    key: "summary",
    header: "Scope",
    render: (row) => <span className="text-xs text-text-secondary">{row.summary}</span>,
  },
];

export function DashboardPage() {
  const { user } = useAuth();
  const healthQuery = useQuery({
    queryKey: ["system-health"],
    queryFn: apiClient.getHealth,
    refetchInterval: 30_000,
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-lg font-semibold text-text-primary">Platform Overview</h1>
          <p className="text-xs text-text-secondary">
            Phase 1 foundation diagnostics and module roadmap status.
          </p>
        </div>
        <Badge tone="info">Phase 1 — Foundation</Badge>
      </div>

      {healthQuery.isError && (
        <ErrorState
          title="Backend health check failed"
          message={
            healthQuery.error instanceof Error
              ? healthQuery.error.message
              : "Unable to reach /api/v1/health."
          }
          onRetry={() => healthQuery.refetch()}
        />
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="text-xs text-text-secondary">API Service</p>
              {healthQuery.isLoading ? (
                <SkeletonBlock className="mt-2 h-5 w-24" />
              ) : (
                <p className="mt-1 font-mono text-base font-semibold text-text-primary">
                  {healthQuery.data?.status ?? "unknown"}
                </p>
              )}
            </div>
            <Activity className="h-5 w-5 text-brand" aria-hidden="true" />
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="text-xs text-text-secondary">PostgreSQL</p>
              {healthQuery.isLoading ? (
                <SkeletonBlock className="mt-2 h-5 w-20" />
              ) : (
                <p className="mt-1 font-mono text-base font-semibold text-text-primary">
                  {healthQuery.data?.checks.database ?? "unknown"}
                </p>
              )}
            </div>
            <Database className="h-5 w-5 text-status-success" aria-hidden="true" />
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="text-xs text-text-secondary">Redis Broker</p>
              {healthQuery.isLoading ? (
                <SkeletonBlock className="mt-2 h-5 w-20" />
              ) : (
                <p className="mt-1 font-mono text-base font-semibold text-text-primary">
                  {healthQuery.data?.checks.redis ?? "unknown"}
                </p>
              )}
            </div>
            <Server className="h-5 w-5 text-status-low" aria-hidden="true" />
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="text-xs text-text-secondary">Authenticated Role</p>
              <p className="mt-1 font-mono text-base font-semibold uppercase text-text-primary">
                {user?.role ?? "—"}
              </p>
            </div>
            <ShieldCheck className="h-5 w-5 text-brand" aria-hidden="true" />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Architecture Module Readiness</CardTitle>
          <span className="font-mono text-xs text-text-muted">
            {NAVIGATION_ITEMS.filter((i) => i.implemented).length} / {NAVIGATION_ITEMS.length} active
          </span>
        </CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={MODULE_COLUMNS}
            rows={NAVIGATION_ITEMS}
            rowKey={(item) => item.path}
          />
        </CardContent>
      </Card>
    </div>
  );
}
