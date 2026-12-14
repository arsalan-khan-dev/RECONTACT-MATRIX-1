import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Badge } from "../../components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { ErrorState, LoadingSpinner } from "../../components/ui/States";
import { apiClient } from "../../lib/apiClient";
import { Button } from "../../components/ui/Button";
import { FormField, Input } from "../../components/ui/FormField";
import { useAuth } from "../auth/AuthContext";
import { Select } from "../../components/ui/Select";

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const WORKSPACE_SLUG_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

export function SettingsPage() {
  const {
    user,
    workspaces,
    activeWorkspace,
    activeWorkspaceRole,
    workspacesLoading,
    workspaceNotice,
    refreshWorkspaces,
  } = useAuth();
  const [workspaceName, setWorkspaceName] = useState("");
  const [workspaceSlug, setWorkspaceSlug] = useState("");
  const [workspaceMessage, setWorkspaceMessage] = useState<string | null>(null);
  const [membershipUserId, setMembershipUserId] = useState("");
  const [membershipRole, setMembershipRole] = useState<"admin" | "analyst" | "viewer">("viewer");
  const normalizedSlug = workspaceSlug.trim().toLowerCase();
  const normalizedUserId = membershipUserId.trim();
  const config = useQuery({
    queryKey: ["auth-config"],
    queryFn: () => apiClient.getAuthConfig(),
  });
  const createWorkspaceMutation = useMutation({
    mutationFn: () =>
      apiClient.createWorkspace({
        name: workspaceName.trim(),
        slug: normalizedSlug,
      }),
    onSuccess: async (workspace) => {
      setWorkspaceName("");
      setWorkspaceSlug("");
      await refreshWorkspaces(workspace.id);
      setWorkspaceMessage("Workspace created.");
    },
  });
  const memberships = useQuery({
    queryKey: ["workspace-memberships", activeWorkspace?.id],
    queryFn: () => apiClient.listWorkspaceMemberships(activeWorkspace!.id),
    enabled: Boolean(activeWorkspace?.id),
  });
  const membershipMutation = useMutation({
    mutationFn: () =>
      apiClient.setWorkspaceMembership(activeWorkspace!.id, {
        user_id: normalizedUserId,
        role: membershipRole,
      }),
    onSuccess: () => {
      setMembershipUserId("");
      memberships.refetch();
    },
  });
  const membershipRemoveMutation = useMutation({
    mutationFn: (userId: string) =>
      apiClient.removeWorkspaceMembership(activeWorkspace!.id, userId),
    onSuccess: () => memberships.refetch(),
  });
  const canCreateWorkspace = user?.role === "admin";
  const canManageMemberships = activeWorkspaceRole === "admin";
  const workspaceNameError =
    workspaceName.trim().length > 0 && workspaceName.trim().length < 2
      ? "Workspace name must contain at least 2 characters."
      : undefined;
  const workspaceSlugError =
    normalizedSlug.length > 0 && !WORKSPACE_SLUG_PATTERN.test(normalizedSlug)
      ? "Use lowercase letters, numbers, and single hyphens."
      : undefined;
  const membershipUserIdError =
    normalizedUserId.length > 0 && !UUID_PATTERN.test(normalizedUserId)
      ? "Enter a valid user UUID."
      : undefined;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-text-primary">Settings</h1>
        <p className="text-xs text-text-secondary">Runtime, session, and security boundary status.</p>
      </div>
      {config.isLoading && <LoadingSpinner label="Loading runtime configuration..." />}
      {config.isError && <ErrorState title="Configuration unavailable" message={config.error.message} onRetry={() => config.refetch()} />}
      {config.isSuccess && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader><CardTitle>Operator Session</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-xs">
              <p><span className="text-text-muted">Email:</span> {user?.email}</p>
              <p><span className="text-text-muted">Role:</span> <Badge>{user?.role}</Badge></p>
              <p><span className="text-text-muted">User ID:</span> <span className="font-mono">{user?.id}</span></p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Application Boundary</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-xs">
              <p><span className="text-text-muted">Dev registration:</span> {config.data.dev_registration_enabled ? "Enabled" : "Disabled"}</p>
              <p><span className="text-text-muted">Initial admin required:</span> {config.data.initial_admin_required ? "Yes" : "No"}</p>
              <p><span className="text-text-muted">Execution mode:</span> <Badge tone="warning">Controlled local fixture only</Badge></p>
              <p className="text-text-secondary">Browser crawling is restricted to the built-in local fixture. No live scanner, credential replay, exploit, or external target traffic is enabled.</p>
            </CardContent>
          </Card>
        </div>
      )}
      <Card>
        <CardHeader><CardTitle>Workspaces</CardTitle></CardHeader>
        <CardContent className="space-y-3 text-xs">
          <p>
            Active workspace: <span className="font-semibold text-text-primary">{activeWorkspace?.name ?? "None"}</span>
          </p>
          {workspaceNotice && (
            <ErrorState
              title="Workspace unavailable"
              message={workspaceNotice}
              onRetry={() => void refreshWorkspaces()}
            />
          )}
          {workspacesLoading ? (
            <LoadingSpinner label="Loading workspace memberships..." />
          ) : workspaces.length === 0 && !workspaceNotice ? (
            <p className="text-text-secondary">You are not a member of any active workspace.</p>
          ) : workspaces.length > 0 ? (
            <p className="text-text-secondary">{workspaces.length} active workspace(s) available.</p>
          ) : null}
          {canCreateWorkspace && (
            <form
              className="grid gap-3 md:grid-cols-3"
              onSubmit={(event) => {
                event.preventDefault();
                setWorkspaceMessage(null);
                createWorkspaceMutation.mutate();
              }}
            >
              <FormField id="workspace-name" label="Workspace name" error={workspaceNameError}>
                <Input
                  id="workspace-name"
                  value={workspaceName}
                  onChange={(event) => setWorkspaceName(event.target.value)}
                  minLength={2}
                  maxLength={120}
                  required
                  hasError={Boolean(workspaceNameError)}
                />
              </FormField>
              <FormField id="workspace-slug" label="Slug" error={workspaceSlugError}>
                <Input
                  id="workspace-slug"
                  mono
                  value={workspaceSlug}
                  onChange={(event) => setWorkspaceSlug(event.target.value)}
                  minLength={2}
                  maxLength={80}
                  required
                  hasError={Boolean(workspaceSlugError)}
                />
              </FormField>
              <div className="flex items-end">
                <Button
                  size="sm"
                  type="submit"
                  disabled={workspaceName.trim().length < 2 || normalizedSlug.length < 2 || Boolean(workspaceSlugError) || createWorkspaceMutation.isPending}
                >
                  {createWorkspaceMutation.isPending ? "Creating..." : "Create workspace"}
                </Button>
              </div>
            </form>
          )}
          {createWorkspaceMutation.isError && (
            <ErrorState title="Workspace creation failed" message={createWorkspaceMutation.error instanceof Error ? createWorkspaceMutation.error.message : "Unable to create workspace."} />
          )}
          {workspaceMessage && <p role="status" className="text-xs text-status-success">{workspaceMessage}</p>}
          {activeWorkspace && (
            <div className="space-y-3 border-t border-border pt-3">
              <h2 className="font-medium text-text-primary">Workspace membership</h2>
              {memberships.isLoading && <LoadingSpinner label="Loading memberships..." />}
              {memberships.isError && (
                <ErrorState
                  title="Memberships unavailable"
                  message={memberships.error instanceof Error ? memberships.error.message : "Unable to load memberships."}
                  onRetry={() => memberships.refetch()}
                />
              )}
              {memberships.isSuccess && memberships.data.length === 0 && (
                <p className="text-text-secondary">No membership records are available.</p>
              )}
              {memberships.isSuccess && memberships.data.length > 0 && (
                <div className="space-y-2">
                  {memberships.data.map((membership) => (
                    <div key={membership.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-border p-2">
                      <span className="font-mono">{membership.user_id}</span>
                      <div className="flex items-center gap-2">
                        <Badge tone={membership.is_active ? "success" : "warning"}>
                          {membership.role}{membership.is_active ? "" : " / removed"}
                        </Badge>
                        {membership.is_active && membership.user_id !== user?.id && (
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={membershipRemoveMutation.isPending}
                            onClick={() => membershipRemoveMutation.mutate(membership.user_id)}
                          >
                            Remove
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {canManageMemberships && (
                <div className="grid gap-3 md:grid-cols-3">
                  <FormField id="membership-user-id" label="User ID" error={membershipUserIdError}>
                    <Input
                      id="membership-user-id"
                      mono
                      value={membershipUserId}
                      onChange={(event) => setMembershipUserId(event.target.value)}
                      placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
                      required
                      hasError={Boolean(membershipUserIdError)}
                    />
                  </FormField>
                  <FormField id="membership-role" label="Workspace role">
                    <Select id="membership-role" value={membershipRole} onChange={(event) => setMembershipRole(event.target.value as "admin" | "analyst" | "viewer")}>
                      <option value="viewer">Viewer</option>
                      <option value="analyst">Analyst</option>
                      <option value="admin">Admin</option>
                    </Select>
                  </FormField>
                  <div className="flex items-end">
                    <Button
                      size="sm"
                      type="button"
                      disabled={!UUID_PATTERN.test(normalizedUserId) || membershipMutation.isPending}
                      onClick={() => membershipMutation.mutate()}
                    >
                      {membershipMutation.isPending ? "Saving..." : "Set membership"}
                    </Button>
                  </div>
                </div>
              )}
              {membershipMutation.isError && (
                <ErrorState title="Membership update failed" message={membershipMutation.error instanceof Error ? membershipMutation.error.message : "Unable to update membership."} />
              )}
              {membershipRemoveMutation.isError && (
                <ErrorState title="Membership removal failed" message={membershipRemoveMutation.error instanceof Error ? membershipRemoveMutation.error.message : "Unable to remove membership."} />
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
