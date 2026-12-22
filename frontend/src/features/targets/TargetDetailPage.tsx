import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, Pencil, Power, PowerOff } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { ConfirmModal } from "../../components/ui/ConfirmModal";
import { FormField, Input } from "../../components/ui/FormField";
import { Select } from "../../components/ui/Select";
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
  const canManageCredentials = user?.role === "admin";

  const [editOpen, setEditOpen] = useState(false);
  const [lifecycleAction, setLifecycleAction] = useState<"activate" | "deactivate" | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [credentialAuthType, setCredentialAuthType] = useState<"basic" | "bearer" | "api_key">("bearer");
  const [credentialUsername, setCredentialUsername] = useState("");
  const [credentialSecret, setCredentialSecret] = useState("");
  const [credentialHeader, setCredentialHeader] = useState("");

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

  const credentialsQuery = useQuery({
    queryKey: ["target-credentials", id],
    queryFn: () => apiClient.getTargetCredentials(id!),
    enabled: Boolean(id) && canManageCredentials,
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

  const credentialMutation = useMutation({
    mutationFn: () =>
      apiClient.setTargetCredentials(id!, {
        auth_type: credentialAuthType,
        username: credentialAuthType === "basic" ? credentialUsername : null,
        secret: credentialSecret,
        header_name: credentialAuthType === "api_key" ? credentialHeader : null,
      }),
    onSuccess: () => {
      setCredentialSecret("");
      setCredentialUsername("");
      setCredentialHeader("");
      queryClient.invalidateQueries({ queryKey: ["target-credentials", id] });
    },
  });

  const credentialDeleteMutation = useMutation({
    mutationFn: () => apiClient.deleteTargetCredentials(id!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["target-credentials", id] });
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

      {canManageCredentials && (
        <Card>
          <CardHeader>
            <CardTitle>Authorized Test Credentials</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {credentialsQuery.isLoading ? (
              <LoadingSpinner label="Checking credential status..." />
            ) : credentialsQuery.isError ? (
              <ErrorState
                title="Credential status unavailable"
                message={credentialsQuery.error instanceof Error ? credentialsQuery.error.message : "Unable to load credential status."}
                onRetry={() => credentialsQuery.refetch()}
              />
            ) : (
              <p className="text-xs text-text-secondary">
                Status: {credentialsQuery.data?.configured ? `Configured (${credentialsQuery.data.auth_type})` : "Not configured"}
              </p>
            )}
            <div className="grid gap-3 md:grid-cols-3">
              <FormField id="credential-auth-type" label="Authentication type">
                <Select
                  id="credential-auth-type"
                  value={credentialAuthType}
                  onChange={(event) => setCredentialAuthType(event.target.value as "basic" | "bearer" | "api_key")}
                >
                  <option value="bearer">Bearer</option>
                  <option value="basic">Basic</option>
                  <option value="api_key">API key</option>
                </Select>
              </FormField>
              {credentialAuthType === "basic" && (
                <FormField id="credential-username" label="Username">
                  <Input id="credential-username" value={credentialUsername} onChange={(event) => setCredentialUsername(event.target.value)} />
                </FormField>
              )}
              {credentialAuthType === "api_key" && (
                <FormField id="credential-header" label="Header name">
                  <Input id="credential-header" value={credentialHeader} onChange={(event) => setCredentialHeader(event.target.value)} placeholder="X-API-Key" />
                </FormField>
              )}
              <FormField id="credential-secret" label="Secret">
                <Input id="credential-secret" type="password" mono value={credentialSecret} onChange={(event) => setCredentialSecret(event.target.value)} autoComplete="off" />
              </FormField>
            </div>
            {credentialMutation.isError && (
              <ErrorState title="Credential update failed" message={credentialMutation.error instanceof Error ? credentialMutation.error.message : "Unable to update credentials."} />
            )}
            <div className="flex gap-2">
              <Button
                size="sm"
                disabled={credentialMutation.isPending || credentialSecret.length === 0 || (credentialAuthType === "basic" && !credentialUsername) || (credentialAuthType === "api_key" && !credentialHeader)}
                onClick={() => credentialMutation.mutate()}
              >
                {credentialMutation.isPending ? "Saving..." : "Save credentials"}
              </Button>
              {credentialsQuery.data?.configured && (
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={credentialDeleteMutation.isPending}
                  onClick={() => credentialDeleteMutation.mutate()}
                >
                  {credentialDeleteMutation.isPending ? "Removing..." : "Remove credentials"}
                </Button>
              )}
            </div>
          </CardContent>
        </Card>
      )}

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

      <div data-testid="execution-modes-info">
        <Card>
        <CardHeader>
          <CardTitle>Execution Modes &amp; Authorized Live Assessment</CardTitle>
          <Link
            to="/assessments"
            className="text-xs font-medium text-brand hover:underline"
          >
            Go to Assessments →
          </Link>
        </CardHeader>
        <CardContent className="space-y-3 text-xs text-text-secondary">
          <p>
            Actual authorized HTTP and API assessment is available through{" "}
            <Link to="/assessments" className="font-medium text-text-primary underline">
              Assessments
            </Link>{" "}
            using the <span className="font-mono text-text-primary">authorized_live</span> execution
            mode.
          </p>
          <div className="grid gap-3 md:grid-cols-3">
            <div className="rounded border border-border bg-surface/60 p-3 space-y-1">
              <p className="font-medium text-text-primary">Simulation (Simulator below)</p>
              <p>
                Evaluates URL and method rules against stored scope policy metadata only. Zero
                network requests.
              </p>
            </div>
            <div className="rounded border border-border bg-surface/60 p-3 space-y-1">
              <p className="font-medium text-text-primary">Synthetic (synthetic)</p>
              <p>
                Offline fixture-only assessment runs for workflow and reporting verification. Zero
                target network requests.
              </p>
            </div>
            <div className="rounded border border-border bg-surface/60 p-3 space-y-1">
              <p className="font-medium text-text-primary">Authorized Live (authorized_live)</p>
              <p>
                Bounded live HTTP/HTTPS web &amp; API assessment (GET/HEAD/OPTIONS, redirect
                rejection, rate-limited, scope-enforced).
              </p>
            </div>
          </div>
          <p className="rounded border border-border bg-surface px-3 py-2">
            <span className="font-medium text-text-primary">Prerequisites for authorized_live:</span>{" "}
            an active target, an approved &amp; active scope policy, and a verified assessment
            authorization record.
          </p>
        </CardContent>
        </Card>
      </div>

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
