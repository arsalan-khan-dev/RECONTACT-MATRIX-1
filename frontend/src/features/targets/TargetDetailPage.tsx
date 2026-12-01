import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, Pencil, Power, PowerOff } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { ConfirmModal } from "../../components/ui/ConfirmModal";
import { ErrorState, LoadingSpinner } from "../../components/ui/States";
import { ApiClientError, apiClient } from "../../lib/apiClient";
import {
  policyAuthStatusTone,
  policyStatusTone,
  targetStatusTone,
} from "../../lib/statusBadges";
import type { TargetCreatePayload } from "../../types/governance";
import { useAuth } from "../auth/AuthContext";
import { ScopePolicySection } from "./ScopePolicySection";
import { ScopeSimulatorCard } from "./ScopeSimulatorCard";
import { TargetFormModal } from "./TargetFormModal";

export function TargetDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canMutate = user?.role === "admin" || user?.role === "analyst";

  const [editOpen, setEditOpen] = useState(false);
  const [lifecycleAction, setLifecycleAction] = useState<"activate" | "deactivate" | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const targetQuery = useQuery({
    queryKey: ["target", id],
    queryFn: () => apiClient.getTarget(id!),
    enabled: Boolean(id),
  });

  const policiesQuery = useQuery({
    queryKey: ["scope-policies", id],
    queryFn: () => apiClient.listScopePolicies(id!),
    enabled: Boolean(id) && targetQuery.isSuccess,
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["target", id] });
    queryClient.invalidateQueries({ queryKey: ["targets"] });
  };

  const updateMutation = useMutation({
    mutationFn: (payload: TargetCreatePayload) => apiClient.updateTarget(id!, payload),
    onSuccess: invalidate,
  });

  const lifecycleMutation = useMutation({
    mutationFn: (action: "activate" | "deactivate") =>
      action === "activate" ? apiClient.activateTarget(id!) : apiClient.deactivateTarget(id!),
    onSuccess: () => {
      setActionError(null);
      setLifecycleAction(null);
      invalidate();
    },
    onError: (err) => {
      setLifecycleAction(null);
      setActionError(err instanceof ApiClientError ? err.message : "Lifecycle update failed.");
    },
  });

  if (targetQuery.isLoading) {
    return <LoadingSpinner label="Loading target governance details..." />;
  }

  if (targetQuery.isError || !targetQuery.data) {
    return (
      <div className="space-y-4">
        <Link
          to="/targets"
          className="inline-flex items-center gap-1.5 text-xs text-brand hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Targets
        </Link>
        <ErrorState
          title="Target Unavailable"
          message={
            targetQuery.error instanceof ApiClientError
              ? targetQuery.error.message
              : "Target could not be found."
          }
          onRetry={() => targetQuery.refetch()}
        />
      </div>
    );
  }

  const target = targetQuery.data;
  const activePolicy = target.active_scope_policy;
  let defaultHost = "";
  try {
    defaultHost = new URL(target.base_url).host;
  } catch {
    defaultHost = "";
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <Link
            to="/targets"
            className="inline-flex items-center gap-1.5 text-xs text-brand hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Targets
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-lg font-semibold text-text-primary">{target.name}</h1>
            <Badge tone={targetStatusTone(target.status)} className="uppercase">
              {target.status}
            </Badge>
            {target.authorization_confirmed ? (
              <Badge tone="success">
                <CheckCircle2 className="h-3 w-3" />
                Authorization Confirmed
              </Badge>
            ) : (
              <Badge tone="warning">Authorization Unconfirmed</Badge>
            )}
          </div>
        </div>

        {canMutate && target.status !== "archived" && (
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => setEditOpen(true)}>
              <Pencil className="h-3.5 w-3.5" />
              Edit Metadata
            </Button>
            {target.status === "active" ? (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setLifecycleAction("deactivate")}
              >
                <PowerOff className="h-3.5 w-3.5 text-status-medium" />
                Deactivate
              </Button>
            ) : (
              <Button size="sm" onClick={() => setLifecycleAction("activate")}>
                <Power className="h-3.5 w-3.5" />
                Activate
              </Button>
            )}
          </div>
        )}
      </div>

      {actionError && <ErrorState title="Lifecycle Error" message={actionError} />}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Target Governance Metadata</CardTitle>
            <Badge tone="neutral" className="uppercase">
              {target.target_type}
            </Badge>
          </CardHeader>
          <CardContent className="grid gap-3 text-xs sm:grid-cols-2">
            <div>
              <p className="text-text-muted">Base URL (Registry Metadata)</p>
              <p className="mt-0.5 font-mono text-text-primary">{target.base_url}</p>
            </div>
            <div>
              <p className="text-text-muted">Lab Reference</p>
              <p className="mt-0.5 font-mono text-text-primary">{target.lab_reference}</p>
            </div>
            <div>
              <p className="text-text-muted">Authorization Reference</p>
              <p className="mt-0.5 text-text-primary">{target.authorization_reference}</p>
            </div>
            <div>
              <p className="text-text-muted">Created / Updated</p>
              <p className="mt-0.5 font-mono text-text-secondary">
                {new Date(target.created_at).toLocaleString()}
              </p>
            </div>
            {target.description && (
              <div className="sm:col-span-2">
                <p className="text-text-muted">Description</p>
                <p className="mt-0.5 text-text-secondary">{target.description}</p>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Active Scope Summary</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {activePolicy ? (
              <>
                <div className="flex items-center justify-between">
                  <span className="text-text-muted">Version</span>
                  <span className="font-mono font-semibold text-text-primary">
                    v{activePolicy.version}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-text-muted">Authorization</span>
                  <Badge tone={policyAuthStatusTone(activePolicy.authorization_status)}>
                    {activePolicy.authorization_status}
                  </Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-text-muted">Policy Status</span>
                  <Badge tone={policyStatusTone(activePolicy.policy_status)}>
                    {activePolicy.policy_status}
                  </Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-text-muted">Rate Limit</span>
                  <span className="font-mono text-text-primary">
                    {activePolicy.max_requests_per_sec} req/s ({activePolicy.scan_intensity})
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-text-muted">Expires</span>
                  <span className="font-mono text-text-secondary">
                    {new Date(activePolicy.expires_at).toLocaleDateString()}
                  </span>
                </div>
              </>
            ) : (
              <p className="text-text-secondary">
                No active scope policy. Governance fails closed until an administrator approves and
                activates a policy version.
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      <ScopePolicySection
        targetId={target.id}
        targetStatus={target.status}
        defaultLabHost={defaultHost}
        policies={policiesQuery.data ?? []}
        isLoading={policiesQuery.isLoading}
        error={
          policiesQuery.isError
            ? policiesQuery.error instanceof Error
              ? policiesQuery.error.message
              : "Failed to load scope policies."
            : null
        }
        onRetry={() => policiesQuery.refetch()}
      />

      <ScopeSimulatorCard targetId={target.id} baseUrl={target.base_url} />

      <TargetFormModal
        open={editOpen}
        initialTarget={target}
        onClose={() => setEditOpen(false)}
        onSubmit={async (payload) => {
          await updateMutation.mutateAsync(payload);
        }}
      />

      <ConfirmModal
        open={Boolean(lifecycleAction)}
        title={lifecycleAction === "activate" ? "Activate Target" : "Deactivate Target"}
        description={
          lifecycleAction === "activate"
            ? "Confirm target activation? Explicit authorization confirmation must be enabled."
            : "Deactivate this target? Simulated scope checks will deny requests while inactive."
        }
        confirmLabel="Confirm"
        onCancel={() => setLifecycleAction(null)}
        onConfirm={() => {
          if (lifecycleAction) lifecycleMutation.mutate(lifecycleAction);
        }}
      />
    </div>
  );
}
