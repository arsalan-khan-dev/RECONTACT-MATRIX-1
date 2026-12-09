import { useQuery } from "@tanstack/react-query";
import { Badge } from "../../components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { ErrorState, LoadingSpinner } from "../../components/ui/States";
import { apiClient } from "../../lib/apiClient";
import { useAuth } from "../auth/AuthContext";

export function SettingsPage() {
  const { user } = useAuth();
  const config = useQuery({
    queryKey: ["auth-config"],
    queryFn: () => apiClient.getAuthConfig(),
  });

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
              <p><span className="text-text-muted">Execution mode:</span> <Badge tone="warning">Synthetic fixture only</Badge></p>
              <p className="text-text-secondary">No crawler, live HTTP scanner, credential replay, exploit, or external target traffic is enabled.</p>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
