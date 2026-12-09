import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { X } from "lucide-react";
import { z } from "zod";
import { Button } from "../../components/ui/Button";
import { FormField, Input } from "../../components/ui/FormField";
import { Select } from "../../components/ui/Select";
import { ErrorState } from "../../components/ui/States";
import { ApiClientError } from "../../lib/apiClient";
import type { ScopePolicyCreatePayload, ScopePolicyRead } from "../../types/governance";

function splitList(raw: string): string[] {
  return raw
    .split(/[\n,]/)
    .map((s) => s.trim())
    .filter(Boolean);
}

const policySchema = z.object({
  allowed_lab_identifiers: z
    .string()
    .refine((v) => splitList(v).length >= 1, "Provide at least one lab identifier (host or host:port)."),
  allowed_hostnames: z
    .string()
    .refine(
      (value) => splitList(value).every((hostname) =>
        hostname.split(".").every((label) =>
          /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(label),
        ),
      ),
      "Use exact hostnames only (no scheme, port, path, or whitespace).",
    ),
  allowed_path_prefixes: z
    .string()
    .refine(
      (v) => {
        const items = splitList(v);
        return items.length >= 1 && items.every((p) => p.startsWith("/") && !p.includes(".."));
      },
      "Allowed path prefixes must start with '/' and not contain '..'.",
    ),
  excluded_paths: z
    .string()
    .refine(
      (v) => splitList(v).every((p) => p.startsWith("/") && !p.includes("..")),
      "Excluded paths must start with '/' and not contain '..'.",
    ),
  max_requests_per_sec: z.coerce.number().int().min(1).max(20),
  scan_intensity: z.enum(["conservative", "standard"]),
  expires_at_local: z.string().refine((val) => {
    const dt = new Date(val);
    return !Number.isNaN(dt.getTime()) && dt.getTime() > Date.now();
  }, "Expiration must be a valid future date/time."),
});

type PolicyFormInputValues = z.input<typeof policySchema>;
type PolicyFormValues = z.output<typeof policySchema>;

function toLocalDatetimeInput(iso: string): string {
  const dt = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T${pad(dt.getHours())}:${pad(dt.getMinutes())}`;
}

interface ScopePolicyFormModalProps {
  open: boolean;
  initialPolicy?: ScopePolicyRead | null;
  defaultLabHost?: string;
  onClose: () => void;
  onSubmit: (payload: ScopePolicyCreatePayload) => Promise<void>;
}

export function ScopePolicyFormModal({
  open,
  initialPolicy = null,
  defaultLabHost = "",
  onClose,
  onSubmit,
}: ScopePolicyFormModalProps) {
  const [apiError, setApiError] = useState<string | null>(null);
  const isEditing = Boolean(initialPolicy);

  const form = useForm<PolicyFormInputValues, unknown, PolicyFormValues>({
    resolver: zodResolver(policySchema),
  });

  useEffect(() => {
    if (!open) return;
    setApiError(null);
    const defaultFuture = new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString();
    if (initialPolicy) {
      form.reset({
        allowed_lab_identifiers: initialPolicy.allowed_lab_identifiers.join(", "),
        allowed_hostnames: initialPolicy.allowed_hostnames.join(", "),
        allowed_path_prefixes: initialPolicy.allowed_path_prefixes.join(", "),
        excluded_paths: initialPolicy.excluded_paths.join(", "),
        max_requests_per_sec: initialPolicy.max_requests_per_sec,
        scan_intensity: initialPolicy.scan_intensity,
        expires_at_local: toLocalDatetimeInput(initialPolicy.expires_at),
      });
    } else {
      form.reset({
        allowed_lab_identifiers: defaultLabHost,
        allowed_hostnames: "",
        allowed_path_prefixes: "/",
        excluded_paths: "",
        max_requests_per_sec: 2,
        scan_intensity: "conservative",
        expires_at_local: toLocalDatetimeInput(defaultFuture),
      });
    }
  }, [open, initialPolicy, defaultLabHost, form]);

  if (!open) return null;

  const handleSubmit = async (values: PolicyFormValues) => {
    setApiError(null);
    try {
      await onSubmit({
        allowed_lab_identifiers: splitList(values.allowed_lab_identifiers),
        allowed_hostnames: splitList(values.allowed_hostnames),
        allowed_path_prefixes: splitList(values.allowed_path_prefixes),
        excluded_paths: splitList(values.excluded_paths),
        max_requests_per_sec: values.max_requests_per_sec,
        scan_intensity: values.scan_intensity,
        expires_at: new Date(values.expires_at_local).toISOString(),
      });
      onClose();
    } catch (err) {
      setApiError(err instanceof ApiClientError ? err.message : "Failed to save scope policy.");
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="policy-modal-title"
    >
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-lg border border-border bg-card shadow-xl">
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <h2 id="policy-modal-title" className="text-sm font-semibold text-text-primary">
            {isEditing
              ? `Edit Draft Policy v${initialPolicy?.version}`
              : "Create New Scope Policy Draft"}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="rounded p-1 text-text-muted hover:bg-surface hover:text-text-primary"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={form.handleSubmit(handleSubmit)} className="space-y-4 p-5" noValidate>
          {apiError && <ErrorState title="Policy Error" message={apiError} />}

          <p className="rounded border border-border bg-surface px-3 py-2 text-xs text-text-secondary">
            Policy rules are inert governance metadata. New drafts start in{" "}
            <code className="font-mono text-text-primary">pending_review</code> and require
            administrator approval.
          </p>

          <FormField
            id="policy-labs"
            label="Allowed Lab Identifiers (comma-separated)"
            hint="Host or host:port without http:// or path (e.g. juice-shop:3000)"
            error={form.formState.errors.allowed_lab_identifiers?.message}
          >
            <Input
              id="policy-labs"
              mono
              hasError={Boolean(form.formState.errors.allowed_lab_identifiers)}
              {...form.register("allowed_lab_identifiers")}
            />
          </FormField>

          <FormField
            id="policy-hostnames"
            label="Allowed Hostnames (exact hostname, comma-separated)"
            hint="Used for authorized HTTPS configuration checks; do not include a scheme, port, or path."
            error={form.formState.errors.allowed_hostnames?.message}
          >
            <Input
              id="policy-hostnames"
              mono
              hasError={Boolean(form.formState.errors.allowed_hostnames)}
              {...form.register("allowed_hostnames")}
            />
          </FormField>

          <FormField
            id="policy-prefixes"
            label="Allowed Path Prefixes (comma-separated)"
            error={form.formState.errors.allowed_path_prefixes?.message}
          >
            <Input
              id="policy-prefixes"
              mono
              hasError={Boolean(form.formState.errors.allowed_path_prefixes)}
              {...form.register("allowed_path_prefixes")}
            />
          </FormField>

          <FormField
            id="policy-excluded"
            label="Excluded Paths (Deny-Wins, comma-separated)"
            error={form.formState.errors.excluded_paths?.message}
          >
            <Input
              id="policy-excluded"
              mono
              placeholder="/api/admin, /rest/user/reset-password"
              hasError={Boolean(form.formState.errors.excluded_paths)}
              {...form.register("excluded_paths")}
            />
          </FormField>

          <div className="grid gap-4 sm:grid-cols-2">
            <FormField
              id="policy-rps"
              label="Max Requests / Sec (1–20)"
              error={form.formState.errors.max_requests_per_sec?.message}
            >
              <Input
                id="policy-rps"
                type="number"
                min={1}
                max={20}
                hasError={Boolean(form.formState.errors.max_requests_per_sec)}
                {...form.register("max_requests_per_sec")}
              />
            </FormField>

            <FormField
              id="policy-intensity"
              label="Scan Intensity Profile"
              error={form.formState.errors.scan_intensity?.message}
            >
              <Select id="policy-intensity" {...form.register("scan_intensity")}>
                <option value="conservative">Conservative</option>
                <option value="standard">Standard</option>
              </Select>
            </FormField>
          </div>

          <FormField
            id="policy-expires"
            label="Policy Expiration (Local Time → UTC)"
            error={form.formState.errors.expires_at_local?.message}
          >
            <Input
              id="policy-expires"
              type="datetime-local"
              hasError={Boolean(form.formState.errors.expires_at_local)}
              {...form.register("expires_at_local")}
            />
          </FormField>

          <div className="flex justify-end gap-2 border-t border-border pt-3">
            <Button type="button" variant="secondary" size="sm" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" size="sm" loading={form.formState.isSubmitting}>
              {isEditing ? "Update Draft" : "Create Draft Version"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
