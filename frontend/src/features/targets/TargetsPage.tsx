import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, CheckCircle2, Eye, Pencil, Plus, Power, PowerOff, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent } from "../../components/ui/Card";
import { ConfirmModal } from "../../components/ui/ConfirmModal";
import { DataTable, type TableColumn } from "../../components/ui/DataTable";
import { Input } from "../../components/ui/FormField";
import { Pagination } from "../../components/ui/Pagination";
import { Select } from "../../components/ui/Select";
import { ErrorState } from "../../components/ui/States";
import { ApiClientError, apiClient } from "../../lib/apiClient";
import { targetStatusTone } from "../../lib/statusBadges";
import type {
  TargetCreatePayload,
  TargetRead,
  TargetStatus,
  TargetType,
} from "../../types/governance";
import { useAuth } from "../auth/AuthContext";
import { TargetFormModal } from "./TargetFormModal";

const PAGE_SIZE = 10;

export function TargetsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canMutate = user?.role === "admin" || user?.role === "analyst";

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<TargetStatus | "">("");
  const [typeFilter, setTypeFilter] = useState<TargetType | "">("");
  const [offset, setOffset] = useState(0);

  const [formOpen, setFormOpen] = useState(false);
  const [editingTarget, setEditingTarget] = useState<TargetRead | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [pendingLifecycle, setPendingLifecycle] = useState<{
    target: TargetRead;
    action: "activate" | "deactivate" | "archive";
  } | null>(null);

  const targetsQuery = useQuery({
    queryKey: ["targets", { search, statusFilter, typeFilter, offset }],
    queryFn: () =>
      apiClient.listTargets({
        search: search.trim() || undefined,
        status: statusFilter || undefined,
        target_type: typeFilter || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
  });

  const invalidateTargets = () => queryClient.invalidateQueries({ queryKey: ["targets"] });

  const createMutation = useMutation({
    mutationFn: (payload: TargetCreatePayload) => apiClient.createTarget(payload),
    onSuccess: invalidateTargets,
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: TargetCreatePayload }) =>
      apiClient.updateTarget(id, payload),
    onSuccess: invalidateTargets,
  });

  const lifecycleMutation = useMutation({
    mutationFn: async ({
      target,
      action,
    }: {
      target: TargetRead;
      action: "activate" | "deactivate" | "archive";
    }) => {
      if (action === "activate") return apiClient.activateTarget(target.id);
      if (action === "deactivate") return apiClient.deactivateTarget(target.id);
      return apiClient.archiveTarget(target.id);
    },
    onSuccess: () => {
      setActionError(null);
      setPendingLifecycle(null);
      invalidateTargets();
    },
    onError: (err) => {
      setPendingLifecycle(null);
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to update target lifecycle.",
      );
    },
  });

  const columns: TableColumn<TargetRead>[] = [
    {
      key: "name",
      header: "Target",
      render: (row) => (
        <Link
          to={`/targets/${row.id}`}
          className="font-medium text-brand hover:underline"
        >
          {row.name}
        </Link>
      ),
    },
    {
      key: "type",
      header: "Type",
      render: (row) => <Badge tone="neutral" className="uppercase">{row.target_type}</Badge>,
    },
    {
      key: "base_url",
      header: "Base URL (Metadata)",
      render: (row) => <span className="font-mono text-xs text-text-secondary">{row.base_url}</span>,
    },
    {
      key: "lab_reference",
      header: "Lab Reference",
      render: (row) => <span className="font-mono text-xs">{row.lab_reference}</span>,
    },
    {
      key: "auth",
      header: "Authorization",
      render: (row) =>
        row.authorization_confirmed ? (
          <Badge tone="success">
            <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
            Confirmed
          </Badge>
        ) : (
          <Badge tone="warning">Unconfirmed</Badge>
        ),
    },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <Badge tone={targetStatusTone(row.status)} className="uppercase">
          {row.status}
        </Badge>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (row) => (
        <div className="flex items-center gap-1.5">
          <Link
            to={`/targets/${row.id}`}
            className="inline-flex h-7 items-center gap-1 rounded border border-border px-2 text-xs text-text-secondary hover:bg-surface hover:text-text-primary"
          >
            <Eye className="h-3 w-3" aria-hidden="true" />
            Details
          </Link>
          {canMutate && row.status !== "archived" && (
            <>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setEditingTarget(row);
                  setFormOpen(true);
                }}
                aria-label={`Edit ${row.name}`}
              >
                <Pencil className="h-3 w-3" />
              </Button>
              {row.status === "active" ? (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setPendingLifecycle({ target: row, action: "deactivate" })}
                  aria-label={`Deactivate ${row.name}`}
                >
                  <PowerOff className="h-3 w-3 text-status-medium" />
                </Button>
              ) : (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setPendingLifecycle({ target: row, action: "activate" })}
                  aria-label={`Activate ${row.name}`}
                >
                  <Power className="h-3 w-3 text-status-success" />
                </Button>
              )}
              {row.status !== "active" && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setPendingLifecycle({ target: row, action: "archive" })}
                  aria-label={`Archive ${row.name}`}
                >
                  <Archive className="h-3 w-3 text-text-muted" />
                </Button>
              )}
            </>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-lg font-semibold text-text-primary">Targets &amp; Scope Registry</h1>
          <p className="text-xs text-text-secondary">
            Authorization-managed isolated laboratory target registry (metadata only; no network probes).
          </p>
        </div>
        {canMutate ? (
          <Button
            size="sm"
            onClick={() => {
              setEditingTarget(null);
              setFormOpen(true);
            }}
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            Register Target
          </Button>
        ) : (
          <Badge tone="neutral">Read-Only (Viewer)</Badge>
        )}
      </div>

      <div className="flex items-start gap-2.5 rounded-lg border border-border bg-surface px-4 py-3 text-xs text-text-secondary">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-brand" aria-hidden="true" />
        <span>
          Registering or activating a target records authorization governance metadata only. It does
          not execute reconnaissance, scanning, or outbound network traffic.
        </span>
      </div>

      {actionError && <ErrorState title="Target Action Failed" message={actionError} />}

      <Card>
        <CardContent className="grid gap-3 sm:grid-cols-3">
          <Input
            aria-label="Search targets"
            placeholder="Search by name or lab reference..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setOffset(0);
            }}
          />
          <Select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as TargetStatus | "");
              setOffset(0);
            }}
          >
            <option value="">All Statuses</option>
            <option value="draft">Draft</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
            <option value="archived">Archived</option>
          </Select>
          <Select
            aria-label="Filter by type"
            value={typeFilter}
            onChange={(e) => {
              setTypeFilter(e.target.value as TargetType | "");
              setOffset(0);
            }}
          >
            <option value="">All Types</option>
            <option value="web">Web</option>
            <option value="api">API</option>
            <option value="hybrid">Hybrid</option>
          </Select>
        </CardContent>
      </Card>

      <div className="rounded-lg border border-border bg-card">
        <DataTable
          columns={columns}
          rows={targetsQuery.data?.items ?? []}
          rowKey={(row) => row.id}
          isLoading={targetsQuery.isLoading}
          error={
            targetsQuery.isError
              ? targetsQuery.error instanceof Error
                ? targetsQuery.error.message
                : "Failed to load targets."
              : null
          }
          onRetry={() => targetsQuery.refetch()}
          emptyTitle="No authorized targets registered"
          emptyDescription="Register an isolated laboratory target to configure scope policies."
        />
        {targetsQuery.data && (
          <Pagination
            total={targetsQuery.data.total}
            limit={targetsQuery.data.limit}
            offset={targetsQuery.data.offset}
            onPageChange={setOffset}
          />
        )}
      </div>

      <TargetFormModal
        open={formOpen}
        initialTarget={editingTarget}
        onClose={() => {
          setFormOpen(false);
          setEditingTarget(null);
        }}
        onSubmit={async (payload) => {
          if (editingTarget) {
            await updateMutation.mutateAsync({ id: editingTarget.id, payload });
          } else {
            await createMutation.mutateAsync(payload);
          }
        }}
      />

      <ConfirmModal
        open={Boolean(pendingLifecycle)}
        title={
          pendingLifecycle
            ? `${pendingLifecycle.action.toUpperCase()} Target — ${pendingLifecycle.target.name}`
            : ""
        }
        description={
          pendingLifecycle?.action === "archive"
            ? "Archiving is permanent and prevents future modifications or policy creation."
            : pendingLifecycle?.action === "activate"
              ? "Activate this target? Explicit authorization confirmation is required by the backend."
              : "Deactivate this target? Simulated scope evaluations will fail closed while inactive."
        }
        confirmLabel={pendingLifecycle?.action === "archive" ? "Archive Target" : "Confirm"}
        variant={pendingLifecycle?.action === "archive" ? "danger" : "primary"}
        onCancel={() => setPendingLifecycle(null)}
        onConfirm={() => {
          if (pendingLifecycle) {
            lifecycleMutation.mutate(pendingLifecycle);
          }
        }}
      />
    </div>
  );
}
