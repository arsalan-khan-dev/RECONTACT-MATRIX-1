import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { FlaskConical } from "lucide-react";
import { z } from "zod";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { FormField, Input } from "../../components/ui/FormField";
import { Select } from "../../components/ui/Select";
import { ErrorState } from "../../components/ui/States";
import { ApiClientError, apiClient } from "../../lib/apiClient";
import type {
  ScopeAuthorizationStatus,
  ScopeDecisionRead,
  ScopePolicyStatus,
} from "../../types/governance";
import { useAuth } from "../auth/AuthContext";

const simSchema = z.object({
  simulated_url: z.string().trim().min(1, "Enter a simulated URL to evaluate."),
  simulated_method: z.enum(["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]),
  simulated_lab_identifier: z.string().optional(),
  simulated_policy_status: z.enum(["", "draft", "active", "disabled"]),
  simulated_authorization_status: z.enum([
    "",
    "pending_review",
    "approved",
    "revoked",
    "expired",
  ]),
});

type SimFormValues = z.infer<typeof simSchema>;

interface ScopeSimulatorCardProps {
  targetId: string;
  baseUrl: string;
}

export function ScopeSimulatorCard({ targetId, baseUrl }: ScopeSimulatorCardProps) {
  const { user } = useAuth();
  const canSimulate = user?.role === "admin" || user?.role === "analyst";

  const [decision, setDecision] = useState<ScopeDecisionRead | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);

  const form = useForm<SimFormValues>({
    resolver: zodResolver(simSchema),
    defaultValues: {
      simulated_url: `${baseUrl.replace(/\/$/, "")}/`,
      simulated_method: "GET",
      simulated_lab_identifier: "",
      simulated_policy_status: "",
      simulated_authorization_status: "",
    },
  });

  if (!canSimulate) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <FlaskConical className="h-4 w-4 text-status-advisory" aria-hidden="true" />
            Scope Governance Simulator
          </CardTitle>
          <Badge tone="planned">SIMULATION ONLY</Badge>
        </CardHeader>
        <CardContent className="text-xs text-text-secondary">
          Scope governance simulation is restricted to Admin and Analyst roles.
        </CardContent>
      </Card>
    );
  }

  const onSubmit = async (values: SimFormValues) => {
    setApiError(null);
    try {
      const res = await apiClient.evaluateSimulatedScope(targetId, {
        simulated_url: values.simulated_url,
        simulated_method: values.simulated_method,
        simulated_lab_identifier: values.simulated_lab_identifier?.trim() || null,
        simulated_policy_status: (values.simulated_policy_status || null) as ScopePolicyStatus | null,
        simulated_authorization_status: (values.simulated_authorization_status ||
          null) as ScopeAuthorizationStatus | null,
      });
      setDecision(res);
    } catch (err) {
      setApiError(err instanceof ApiClientError ? err.message : "Simulation request failed.");
    }
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-2">
          <FlaskConical className="h-4 w-4 text-status-advisory" aria-hidden="true" />
          <CardTitle>Scope Governance Simulator</CardTitle>
        </div>
        <Badge tone="planned">SIMULATION ONLY — NO NETWORK REQUESTS</Badge>
      </CardHeader>

      <CardContent className="space-y-4">
        <p className="rounded border border-border bg-surface px-3 py-2 text-xs text-text-secondary">
          <span className="font-medium text-text-primary">Simulator only:</span> This notice
          applies only to the Scope Governance Simulator. It evaluates inert simulated metadata
          against the target&apos;s stored governance policy on the backend—zero HTTP requests, DNS
          lookups, or target probes are performed here.
        </p>

        {apiError && <ErrorState title="Simulation Error" message={apiError} />}

        <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
          <div className="grid gap-4 sm:grid-cols-4">
            <div className="sm:col-span-3">
              <FormField
                id="sim-url"
                label="Simulated Request URL"
                error={form.formState.errors.simulated_url?.message}
              >
                <Input
                  id="sim-url"
                  mono
                  hasError={Boolean(form.formState.errors.simulated_url)}
                  {...form.register("simulated_url")}
                />
              </FormField>
            </div>
            <FormField id="sim-method" label="Method">
              <Select id="sim-method" {...form.register("simulated_method")}>
                <option value="GET">GET</option>
                <option value="POST">POST</option>
                <option value="PUT">PUT</option>
                <option value="PATCH">PATCH</option>
                <option value="DELETE">DELETE</option>
                <option value="HEAD">HEAD</option>
                <option value="OPTIONS">OPTIONS</option>
              </Select>
            </FormField>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <FormField id="sim-lab" label="Simulated Lab ID (Optional)">
              <Input
                id="sim-lab"
                mono
                placeholder="juice-shop:3000"
                {...form.register("simulated_lab_identifier")}
              />
            </FormField>
            <FormField id="sim-pol-state" label="What-If Policy State">
              <Select id="sim-pol-state" {...form.register("simulated_policy_status")}>
                <option value="">Use Stored Policy</option>
                <option value="active">active</option>
                <option value="draft">draft</option>
                <option value="disabled">disabled</option>
              </Select>
            </FormField>
            <FormField id="sim-auth-state" label="What-If Auth State">
              <Select id="sim-auth-state" {...form.register("simulated_authorization_status")}>
                <option value="">Use Stored Auth</option>
                <option value="approved">approved</option>
                <option value="pending_review">pending_review</option>
                <option value="revoked">revoked</option>
                <option value="expired">expired</option>
              </Select>
            </FormField>
          </div>

          <Button type="submit" size="sm" loading={form.formState.isSubmitting}>
            Run Simulated Policy Check
          </Button>
        </form>

        {decision && (
          <div
            data-testid="simulation-result"
            className="rounded-lg border border-border bg-surface p-4 space-y-2"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Badge tone={decision.allowed ? "success" : "critical"}>
                  {decision.allowed ? "SIMULATED: ALLOWED" : "SIMULATED: DENIED"}
                </Badge>
                <span className="font-mono text-xs font-semibold text-text-primary">
                  {decision.reason_code}
                </span>
              </div>
              <span className="font-mono text-[11px] text-text-muted">
                Evaluated: {new Date(decision.evaluated_at).toLocaleString()}
              </span>
            </div>
            <p className="text-xs text-text-secondary">{decision.message}</p>
            <div className="grid gap-2 pt-1 font-mono text-[11px] text-text-muted sm:grid-cols-3">
              <div>
                Policy:{" "}
                <span className="text-text-primary">
                  {decision.policy_version ? `v${decision.policy_version}` : "None"}
                </span>
              </div>
              <div>
                Matched Rule:{" "}
                <span className="text-text-primary">{decision.matched_rule ?? "—"}</span>
              </div>
              <div>
                Normalized:{" "}
                <span className="text-text-primary">
                  {decision.normalized_host ?? "—"}
                  {decision.normalized_path ?? ""}
                </span>
              </div>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
