import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Eye, Lock, X } from "lucide-react";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent } from "../../components/ui/Card";
import { DataTable, type TableColumn } from "../../components/ui/DataTable";
import { Input } from "../../components/ui/FormField";
import { Pagination } from "../../components/ui/Pagination";
import { Select } from "../../components/ui/Select";
import { ErrorState } from "../../components/ui/States";
import { ApiClientError, apiClient } from "../../lib/apiClient";
import { auditOutcomeTone } from "../../lib/statusBadges";
import type { AuditLogRead, AuditOutcome } from "../../types/governance";
import { useAuth } from "../auth/AuthContext";

const PAGE_SIZE = 15;

export function AuditLogsPage() {
  const { user } = useAuth();
  const canViewAudit = user?.role === "admin" || user?.role === "analyst";

  const [eventType, setEventType] = useState("");
  const [resourceType, setResourceType] = useState("");
  const [outcome, setOutcome] = useState<AuditOutcome | "">("");
  const [actorId, setActorId] = useState("");
  const [offset, setOffset] = useState(0);
  const [selectedEvent, setSelectedEvent] = useState<AuditLogRead | null>(null);

  const auditQuery = useQuery({
    queryKey: ["audit-logs", { eventType, resourceType, outcome, actorId, offset }],
    queryFn: () =>
      apiClient.listAuditLogs({
        event_type: eventType.trim() || undefined,
        resource_type: resourceType.trim() || undefined,
        outcome: outcome || undefined,
        actor_id: actorId.trim() || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
    enabled: canViewAudit,
  });

  if (!canViewAudit) {
    return (
      <div className="space-y-4">
        <h1 className="text-lg font-semibold text-text-primary">Audit Logs</h1>
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-status-medium/40 bg-status-medium/10 p-4 text-sm text-text-secondary"
        >
          <Lock className="mt-0.5 h-5 w-5 shrink-0 text-status-medium" aria-hidden="true" />
          <div>
            <h2 className="font-semibold text-text-primary">Access Restricted (403)</h2>
            <p className="mt-0.5 text-xs">
              Audit log inspection is restricted to Admin and Analyst roles. Viewers do not have
              permission to access governance audit trails.
            </p>
          </div>
        </div>
      </div>
    );
  }

  const columns: TableColumn<AuditLogRead>[] = [
    {
      key: "created_at",
      header: "Timestamp",
      render: (row) => (
        <span className="font-mono text-xs tabular-nums text-text-secondary">
          {new Date(row.created_at).toLocaleString()}
        </span>
      ),
    },
    {
      key: "actor",
      header: "Actor",
      render: (row) => (
        <span className="font-mono text-xs text-text-primary">
          {row.actor_email ?? "system / anonymous"}
        </span>
      ),
    },
    {
      key: "event_type",
      header: "Event Type",
      render: (row) => <span className="font-mono text-xs text-brand">{row.event_type}</span>,
    },
    {
      key: "resource",
      header: "Resource",
      render: (row) => (
        <span className="font-mono text-xs text-text-secondary">
          {row.resource_type}
          {row.resource_id ? `:${row.resource_id.slice(0, 12)}` : ""}
        </span>
      ),
    },
    {
      key: "outcome",
      header: "Outcome",
      render: (row) => (
        <Badge tone={auditOutcomeTone(row.outcome)} className="uppercase">
          {row.outcome}
        </Badge>
      ),
    },
    {
      key: "correlation_id",
      header: "Correlation ID",
      render: (row) => (
        <span className="font-mono text-[11px] text-text-muted">
          {row.correlation_id.slice(0, 16)}
        </span>
      ),
    },
    {
      key: "inspect",
      header: "Details",
      render: (row) => (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setSelectedEvent(row)}
          aria-label={`Inspect audit event ${row.event_type}`}
        >
          <Eye className="h-3.5 w-3.5" />
        </Button>
      ),
    },
  ];

  const queryErrorMessage = auditQuery.isError
    ? auditQuery.error instanceof ApiClientError
      ? auditQuery.error.message
      : "Failed to load audit logs."
    : null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold text-text-primary">Audit Logs</h1>
          <p className="text-xs text-text-secondary">
            Read-only, append-only governance &amp; security event trail with sanitized metadata.
          </p>
        </div>
        <Badge tone="neutral">Read-Only</Badge>
      </div>

      <Card>
        <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Input
            aria-label="Filter by event type"
            placeholder="Event type (e.g. target.created)"
            value={eventType}
            onChange={(e) => {
              setEventType(e.target.value);
              setOffset(0);
            }}
          />
          <Input
            aria-label="Filter by resource type"
            placeholder="Resource type (e.g. scope_policy)"
            value={resourceType}
            onChange={(e) => {
              setResourceType(e.target.value);
              setOffset(0);
            }}
          />
          <Select
            aria-label="Filter by outcome"
            value={outcome}
            onChange={(e) => {
              setOutcome(e.target.value as AuditOutcome | "");
              setOffset(0);
            }}
          >
            <option value="">All Outcomes</option>
            <option value="success">Success</option>
            <option value="denied">Denied</option>
            <option value="failure">Failure</option>
          </Select>
          <Input
            aria-label="Filter by actor ID"
            placeholder="Actor UUID (optional)"
            mono
            value={actorId}
            onChange={(e) => {
              setActorId(e.target.value);
              setOffset(0);
            }}
          />
        </CardContent>
      </Card>

      {queryErrorMessage && (
        <ErrorState
          title="Audit Query Failed"
          message={queryErrorMessage}
          onRetry={() => auditQuery.refetch()}
        />
      )}

      <div className="rounded-lg border border-border bg-card">
        <DataTable
          columns={columns}
          rows={auditQuery.data?.items ?? []}
          rowKey={(row) => row.id}
          isLoading={auditQuery.isLoading}
          emptyTitle="No audit events match filters"
          emptyDescription="Adjust filter criteria or perform governance actions to generate events."
        />
        {auditQuery.data && (
          <Pagination
            total={auditQuery.data.total}
            limit={auditQuery.data.limit}
            offset={auditQuery.data.offset}
            onPageChange={setOffset}
          />
        )}
      </div>

      {selectedEvent && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="audit-detail-title"
        >
          <div className="w-full max-w-xl rounded-lg border border-border bg-card shadow-xl">
            <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
              <h2 id="audit-detail-title" className="font-mono text-sm font-semibold text-text-primary">
                {selectedEvent.event_type}
              </h2>
              <button
                type="button"
                onClick={() => setSelectedEvent(null)}
                aria-label="Close audit detail"
                className="rounded p-1 text-text-muted hover:bg-surface hover:text-text-primary"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-3 p-5 text-xs">
              <div className="grid gap-2 sm:grid-cols-2">
                <div>
                  <span className="text-text-muted">Actor:</span>{" "}
                  <span className="font-mono text-text-primary">
                    {selectedEvent.actor_email ?? "system"}
                  </span>
                </div>
                <div>
                  <span className="text-text-muted">Outcome:</span>{" "}
                  <Badge tone={auditOutcomeTone(selectedEvent.outcome)}>
                    {selectedEvent.outcome}
                  </Badge>
                </div>
                <div>
                  <span className="text-text-muted">Resource:</span>{" "}
                  <span className="font-mono text-text-primary">
                    {selectedEvent.resource_type} ({selectedEvent.resource_id ?? "—"})
                  </span>
                </div>
                <div>
                  <span className="text-text-muted">Correlation ID:</span>{" "}
                  <span className="font-mono text-text-primary">
                    {selectedEvent.correlation_id}
                  </span>
                </div>
              </div>
              <div>
                <p className="mb-1 text-text-muted">Sanitized Metadata</p>
                <pre className="max-h-64 overflow-auto rounded border border-border bg-surface p-3 font-mono text-[11px] text-text-primary">
                  {JSON.stringify(selectedEvent.metadata, null, 2)}
                </pre>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
