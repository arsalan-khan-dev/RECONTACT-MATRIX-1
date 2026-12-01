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
import type { TargetCreatePayload, TargetRead } from "../../types/governance";

const targetSchema = z.object({
  name: z.string().trim().min(2, "Name must be at least 2 characters.").max(120),
  description: z.string().max(2000).optional(),
  target_type: z.enum(["web", "api", "hybrid"]),
  base_url: z
    .string()
    .trim()
    .refine((val) => {
      try {
        const u = new URL(val);
        return (u.protocol === "http:" || u.protocol === "https:") && !u.hash;
      } catch {
        return false;
      }
    }, "Enter a valid http:// or https:// URL without a fragment."),
  lab_reference: z.string().trim().min(2, "Lab reference is required.").max(120),
  authorization_reference: z
    .string()
    .trim()
    .min(3, "Authorization reference is required.")
    .max(255),
  authorization_confirmed: z.boolean(),
});

type TargetFormValues = z.infer<typeof targetSchema>;

interface TargetFormModalProps {
  open: boolean;
  initialTarget?: TargetRead | null;
  onClose: () => void;
  onSubmit: (payload: TargetCreatePayload) => Promise<void>;
}

export function TargetFormModal({
  open,
  initialTarget = null,
  onClose,
  onSubmit,
}: TargetFormModalProps) {
  const [apiError, setApiError] = useState<string | null>(null);
  const isEditing = Boolean(initialTarget);

  const form = useForm<TargetFormValues>({
    resolver: zodResolver(targetSchema),
    defaultValues: {
      name: "",
      description: "",
      target_type: "web",
      base_url: "http://",
      lab_reference: "",
      authorization_reference: "",
      authorization_confirmed: false,
    },
  });

  useEffect(() => {
    if (!open) return;
    setApiError(null);
    if (initialTarget) {
      form.reset({
        name: initialTarget.name,
        description: initialTarget.description ?? "",
        target_type: initialTarget.target_type,
        base_url: initialTarget.base_url,
        lab_reference: initialTarget.lab_reference,
        authorization_reference: initialTarget.authorization_reference,
        authorization_confirmed: initialTarget.authorization_confirmed,
      });
    } else {
      form.reset({
        name: "",
        description: "",
        target_type: "web",
        base_url: "http://",
        lab_reference: "",
        authorization_reference: "",
        authorization_confirmed: false,
      });
    }
  }, [open, initialTarget, form]);

  if (!open) return null;

  const handleFormSubmit = async (values: TargetFormValues) => {
    setApiError(null);
    try {
      await onSubmit({
        name: values.name,
        description: values.description?.trim() ? values.description.trim() : null,
        target_type: values.target_type,
        base_url: values.base_url,
        lab_reference: values.lab_reference,
        authorization_reference: values.authorization_reference,
        authorization_confirmed: values.authorization_confirmed,
      });
      onClose();
    } catch (err) {
      setApiError(err instanceof ApiClientError ? err.message : "Failed to save target.");
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="target-form-title"
    >
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-lg border border-border bg-card shadow-xl">
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <h2 id="target-form-title" className="text-sm font-semibold text-text-primary">
            {isEditing ? `Edit Target — ${initialTarget?.name}` : "Register Isolated Lab Target"}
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

        <form onSubmit={form.handleSubmit(handleFormSubmit)} className="space-y-4 p-5" noValidate>
          {apiError && <ErrorState title="Validation / API Error" message={apiError} />}

          <FormField id="target-name" label="Target Name" error={form.formState.errors.name?.message}>
            <Input
              id="target-name"
              placeholder="JuiceShop-Lab"
              hasError={Boolean(form.formState.errors.name)}
              {...form.register("name")}
            />
          </FormField>

          <div className="grid gap-4 sm:grid-cols-2">
            <FormField
              id="target-type"
              label="Target Type"
              error={form.formState.errors.target_type?.message}
            >
              <Select id="target-type" {...form.register("target_type")}>
                <option value="web">Web Application</option>
                <option value="api">REST API</option>
                <option value="hybrid">Hybrid (Web + API)</option>
              </Select>
            </FormField>

            <FormField
              id="target-lab-ref"
              label="Lab Reference"
              error={form.formState.errors.lab_reference?.message}
            >
              <Input
                id="target-lab-ref"
                mono
                placeholder="docker-lab-juice-shop"
                hasError={Boolean(form.formState.errors.lab_reference)}
                {...form.register("lab_reference")}
              />
            </FormField>
          </div>

          <FormField
            id="target-base-url"
            label="Base URL (Registry Metadata Only)"
            hint="Syntactic URL only; no network requests are made."
            error={form.formState.errors.base_url?.message}
          >
            <Input
              id="target-base-url"
              mono
              placeholder="http://juice-shop:3000"
              hasError={Boolean(form.formState.errors.base_url)}
              {...form.register("base_url")}
            />
          </FormField>

          <FormField
            id="target-auth-ref"
            label="Authorization Documentation Reference"
            error={form.formState.errors.authorization_reference?.message}
          >
            <Input
              id="target-auth-ref"
              placeholder="LAB-AUTH-2026-01"
              hasError={Boolean(form.formState.errors.authorization_reference)}
              {...form.register("authorization_reference")}
            />
          </FormField>

          <FormField
            id="target-desc"
            label="Description (Optional)"
            error={form.formState.errors.description?.message}
          >
            <Input id="target-desc" placeholder="Isolated lab environment notes" {...form.register("description")} />
          </FormField>

          <label className="flex items-start gap-2.5 rounded border border-border bg-surface p-3 text-xs text-text-secondary">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 rounded border-border bg-card accent-brand"
              {...form.register("authorization_confirmed")}
            />
            <span>
              I confirm this isolated laboratory target is explicitly authorized for assessment
              governance. (Target activation requires this attestation; scanning still requires
              an approved scope policy.)
            </span>
          </label>

          <div className="flex justify-end gap-2 border-t border-border pt-3">
            <Button type="button" variant="secondary" size="sm" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" size="sm" loading={form.formState.isSubmitting}>
              {isEditing ? "Save Changes" : "Create Draft Target"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
