import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { Button } from "../../components/ui/Button";
import { FormField, Input } from "../../components/ui/FormField";
import { Select } from "../../components/ui/Select";
import { ErrorState } from "../../components/ui/States";
import { ApiClientError } from "../../lib/apiClient";
import type { TargetRead } from "../../types/governance";
import type {
  AssessmentCreatePayload,
  AssessmentRead,
  AssessmentType,
  AssessmentUpdatePayload,
} from "../../types/phase3";

interface AssessmentFormModalProps {
  open: boolean;
  initialAssessment?: AssessmentRead | null;
  targets: TargetRead[];
  onClose: () => void;
  onSubmit: (
    payload: AssessmentCreatePayload | AssessmentUpdatePayload,
    assessmentId?: string,
  ) => Promise<void>;
}

export function AssessmentFormModal({
  open,
  initialAssessment = null,
  targets,
  onClose,
  onSubmit,
}: AssessmentFormModalProps) {
  const [name, setName] = useState("");
  const [targetId, setTargetId] = useState("");
  const [assessmentType, setAssessmentType] = useState<AssessmentType>("web");
  const [description, setDescription] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setName(initialAssessment?.name ?? "");
    setTargetId(initialAssessment?.target_id ?? "");
    setAssessmentType(initialAssessment?.assessment_type ?? "web");
    setDescription(initialAssessment?.description ?? "");
    setNotes(initialAssessment?.notes ?? "");
    setError(null);
  }, [open, initialAssessment?.id]);

  useEffect(() => {
    if (!open || initialAssessment || targetId || targets.length === 0) return;
    setTargetId(targets[0].id);
  }, [open, initialAssessment, targetId, targets]);

  if (!open) return null;

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setSaving(true);
    try {
      if (initialAssessment) {
        await onSubmit(
          {
            name: name.trim(),
            assessment_type: assessmentType,
            description,
            notes,
          },
          initialAssessment.id,
        );
      } else {
        await onSubmit({
          target_id: targetId,
          name: name.trim(),
          assessment_type: assessmentType,
          description: description.trim() || null,
          notes: notes.trim() || null,
        });
      }
      onClose();
    } catch (reason) {
      setError(
        reason instanceof ApiClientError ? reason.message : "Unable to save the assessment.",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="assessment-form-title"
    >
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-lg border border-border bg-card shadow-xl">
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <h2 id="assessment-form-title" className="text-sm font-semibold text-text-primary">
            {initialAssessment ? "Edit Draft Assessment" : "Create Assessment Record"}
          </h2>
          <button type="button" onClick={onClose} aria-label="Close assessment form">
            <X className="h-4 w-4 text-text-muted" aria-hidden="true" />
          </button>
        </div>
        <form className="space-y-4 p-5" onSubmit={submit}>
          {error && <ErrorState title="Assessment Save Failed" message={error} />}
          {!initialAssessment && (
            <FormField id="assessment-target" label="Active Target">
              <Select
                id="assessment-target"
                required
                value={targetId}
                onChange={(event) => setTargetId(event.target.value)}
              >
                {targets.map((target) => (
                  <option key={target.id} value={target.id}>
                    {target.name}
                  </option>
                ))}
              </Select>
              {targets.length === 0 && (
                <p className="text-xs text-status-medium">
                  No active targets are available for a new assessment.
                </p>
              )}
            </FormField>
          )}
          <FormField id="assessment-name" label="Assessment Name">
            <Input
              id="assessment-name"
              required
              minLength={2}
              maxLength={150}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </FormField>
          <FormField id="assessment-type" label="Assessment Type">
            <Select
              id="assessment-type"
              value={assessmentType}
              onChange={(event) => setAssessmentType(event.target.value as AssessmentType)}
            >
              <option value="web">Web</option>
              <option value="api">API</option>
              <option value="hybrid">Hybrid</option>
            </Select>
          </FormField>
          <FormField id="assessment-description" label="Description (Optional)">
            <textarea
              id="assessment-description"
              maxLength={2000}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              className="min-h-20 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text-primary"
            />
          </FormField>
          <FormField id="assessment-notes" label="Notes (Optional)">
            <textarea
              id="assessment-notes"
              maxLength={4000}
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              className="min-h-20 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text-primary"
            />
          </FormField>
          <div className="flex justify-end gap-2 border-t border-border pt-3">
            <Button type="button" variant="secondary" size="sm" onClick={onClose}>
              Cancel
            </Button>
            <Button
              type="submit"
              size="sm"
              loading={saving}
              disabled={!name.trim() || (!initialAssessment && !targetId)}
            >
              {initialAssessment ? "Save Draft" : "Create Draft Assessment"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
