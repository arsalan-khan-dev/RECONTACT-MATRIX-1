import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { Button } from "../../components/ui/Button";
import { FormField, Input } from "../../components/ui/FormField";
import { Select } from "../../components/ui/Select";
import { ErrorState } from "../../components/ui/States";
import { ApiClientError } from "../../lib/apiClient";
import type {
  AssessmentRead,
  EvidenceCreatePayload,
  EvidenceProvenance,
  EvidenceType,
  FindingCreatePayload,
  FindingEvidenceRead,
  FindingRead,
  FindingSeverity,
  RiskPriority,
} from "../../types/phase3";

const SEVERITIES: FindingSeverity[] = ["critical", "high", "medium", "low", "info"];
const PRIORITIES: RiskPriority[] = ["p1", "p2", "p3", "p4"];

interface FindingFormModalProps {
  open: boolean;
  mode: "create" | "edit";
  finding?: FindingRead | null;
  assessments?: AssessmentRead[];
  isAdmin: boolean;
  onClose: () => void;
  onSubmit: (payload: FindingCreatePayload | Record<string, unknown>, assessmentId?: string) => Promise<void>;
}

export function FindingFormModal({
  open,
  mode,
  finding = null,
  assessments = [],
  isAdmin,
  onClose,
  onSubmit,
}: FindingFormModalProps) {
  const [assessmentId, setAssessmentId] = useState("");
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("");
  const [severity, setSeverity] = useState<FindingSeverity>("medium");
  const [priority, setPriority] = useState<RiskPriority>("p3");
  const [riskScore, setRiskScore] = useState("");
  const [component, setComponent] = useState("");
  const [description, setDescription] = useState("");
  const [remediation, setRemediation] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const initialAssessmentId = assessments[0]?.id ?? "";

  useEffect(() => {
    if (!open) return;
    setAssessmentId(initialAssessmentId);
    setTitle(finding?.title ?? "");
    setCategory(finding?.category ?? "");
    setSeverity(finding?.severity ?? "medium");
    setPriority(finding?.risk_priority ?? "p3");
    setRiskScore(finding?.risk_score == null ? "" : String(finding.risk_score));
    setComponent(finding?.affected_component ?? "");
    setDescription(finding?.description ?? "");
    setRemediation(finding?.remediation_guidance ?? "");
    setError(null);
  }, [open, finding, initialAssessmentId]);

  if (!open) return null;

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (mode === "create") {
        await onSubmit(
          {
            title: title.trim(),
            category: category.trim(),
            severity,
            risk_priority: priority,
            risk_score: riskScore === "" ? null : Number(riskScore),
            affected_component: component.trim(),
            description: description.trim(),
            remediation_guidance: remediation.trim(),
          },
          assessmentId,
        );
      } else {
        const payload: Record<string, unknown> = {
          title: title.trim(),
          category: category.trim(),
          risk_priority: priority,
          risk_score: riskScore === "" ? null : Number(riskScore),
          affected_component: component.trim(),
          description: description.trim(),
          remediation_guidance: remediation.trim(),
        };
        if (isAdmin) payload.severity = severity;
        await onSubmit(payload);
      }
      onClose();
    } catch (reason) {
      setError(reason instanceof ApiClientError ? reason.message : "Unable to save the finding.");
    } finally {
      setSaving(false);
    }
  };

  const activeAssessments = assessments.filter(
    (assessment) => !["completed", "cancelled"].includes(assessment.status),
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="finding-form-title"
    >
      <div className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-lg border border-border bg-card shadow-xl">
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <h2 id="finding-form-title" className="text-sm font-semibold text-text-primary">
            {mode === "create" ? "Create Synthetic Finding" : "Edit Finding Metadata"}
          </h2>
          <button type="button" onClick={onClose} aria-label="Close finding form">
            <X className="h-4 w-4 text-text-muted" aria-hidden="true" />
          </button>
        </div>
        <form className="space-y-4 p-5" onSubmit={submit}>
          {error && <ErrorState title="Finding Save Failed" message={error} />}
          <p className="text-xs text-text-secondary">
            Synthetic assessment record only. Do not enter credentials, real user data, payloads, or
            raw request/response content.
          </p>
          {mode === "create" && (
            <FormField id="finding-assessment" label="Assessment">
              <Select
                id="finding-assessment"
                required
                value={assessmentId}
                onChange={(event) => setAssessmentId(event.target.value)}
              >
                {activeAssessments.map((assessment) => (
                  <option key={assessment.id} value={assessment.id}>
                    {assessment.name} ({assessment.status})
                  </option>
                ))}
              </Select>
              {activeAssessments.length === 0 && (
                <p className="text-xs text-status-medium">No eligible assessments are available.</p>
              )}
            </FormField>
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id="finding-title" label="Title">
              <Input id="finding-title" required minLength={3} maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} />
            </FormField>
            <FormField id="finding-category" label="Category">
              <Input id="finding-category" required minLength={2} maxLength={100} value={category} onChange={(event) => setCategory(event.target.value)} />
            </FormField>
            <FormField id="finding-severity" label={`Severity${mode === "edit" && !isAdmin ? " (admin-only override)" : ""}`}>
              <Select
                id="finding-severity"
                value={severity}
                disabled={mode === "edit" && !isAdmin}
                onChange={(event) => setSeverity(event.target.value as FindingSeverity)}
              >
                {SEVERITIES.map((value) => <option key={value} value={value}>{value}</option>)}
              </Select>
            </FormField>
            <FormField id="finding-priority" label="Risk priority">
              <Select id="finding-priority" value={priority} onChange={(event) => setPriority(event.target.value as RiskPriority)}>
                {PRIORITIES.map((value) => <option key={value} value={value}>{value.toUpperCase()}</option>)}
              </Select>
            </FormField>
            <FormField id="finding-risk-score" label="Risk score (0–10, optional)">
              <Input
                id="finding-risk-score"
                type="number"
                min="0"
                max="10"
                step="0.1"
                value={riskScore}
                onChange={(event) => setRiskScore(event.target.value)}
              />
            </FormField>
            <FormField id="finding-component" label="Affected component">
              <Input id="finding-component" required maxLength={255} value={component} onChange={(event) => setComponent(event.target.value)} />
            </FormField>
          </div>
          <FormField id="finding-description" label="Synthetic description">
            <textarea id="finding-description" required minLength={5} maxLength={4000} value={description} onChange={(event) => setDescription(event.target.value)} className="min-h-24 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text-primary" />
          </FormField>
          <FormField id="finding-remediation" label="Remediation guidance">
            <textarea id="finding-remediation" required minLength={5} maxLength={4000} value={remediation} onChange={(event) => setRemediation(event.target.value)} className="min-h-24 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text-primary" />
          </FormField>
          <div className="flex justify-end gap-2 border-t border-border pt-3">
            <Button type="button" variant="secondary" size="sm" onClick={onClose}>Cancel</Button>
            <Button
              type="submit"
              size="sm"
              loading={saving}
              disabled={
                !title.trim() ||
                !category.trim() ||
                !component.trim() ||
                description.trim().length < 5 ||
                remediation.trim().length < 5 ||
                (mode === "create" && !assessmentId)
              }
            >
              {mode === "create" ? "Create Finding" : "Save Metadata"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

const EVIDENCE_TYPES: EvidenceType[] = [
  "synthetic_observation",
  "configuration_note",
  "header_snapshot",
  "schema_reference",
];
const PROVENANCE: EvidenceProvenance[] = [
  "documentation_example",
  "manual_simulation",
  "synthetic_dataset",
  "synthetic_fixture",
  "test_harness",
];

export function EvidenceFormModal({
  open,
  evidence,
  onClose,
  onSubmit,
}: {
  open: boolean;
  evidence?: FindingEvidenceRead | null;
  onClose: () => void;
  onSubmit: (payload: EvidenceCreatePayload | Record<string, unknown>) => Promise<void>;
}) {
  const [reference, setReference] = useState("");
  const [type, setType] = useState<EvidenceType>("synthetic_observation");
  const [description, setDescription] = useState("");
  const [provenance, setProvenance] = useState<EvidenceProvenance>("manual_simulation");
  const [integrityHash, setIntegrityHash] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setReference(evidence?.evidence_reference ?? "");
    setType(evidence?.evidence_type ?? "synthetic_observation");
    setDescription(evidence?.description ?? "");
    setProvenance(
      PROVENANCE.find((value) => value === evidence?.provenance) ?? "manual_simulation",
    );
    setIntegrityHash(true);
    setError(null);
  }, [open, evidence]);

  if (!open) return null;

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (evidence) {
        await onSubmit({ evidence_type: type, description: description.trim(), provenance });
      } else {
        await onSubmit({
          evidence_reference: reference.trim(),
          evidence_type: type,
          description: description.trim(),
          provenance,
          generate_integrity_hash: integrityHash,
        });
      }
      onClose();
    } catch (reason) {
      setError(reason instanceof ApiClientError ? reason.message : "Unable to save evidence metadata.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4" role="dialog" aria-modal="true" aria-labelledby="evidence-form-title">
      <div className="w-full max-w-lg space-y-4 rounded-lg border border-border bg-card p-5">
        <div className="flex items-center justify-between">
          <h2 id="evidence-form-title" className="text-sm font-semibold text-text-primary">
            {evidence ? "Edit Synthetic Evidence Metadata" : "Add Synthetic Evidence Metadata"}
          </h2>
          <button type="button" onClick={onClose} aria-label="Close evidence form">
            <X className="h-4 w-4 text-text-muted" aria-hidden="true" />
          </button>
        </div>
        {error && <ErrorState title="Evidence Save Failed" message={error} />}
        <p className="text-xs text-text-secondary">
          Metadata only. File uploads, credentials, personal data, exploit payloads, and raw
          request/response data are not supported.
        </p>
        <form className="space-y-3" onSubmit={submit}>
          {!evidence && (
            <FormField id="evidence-reference" label="Evidence reference (2–64 safe characters)">
              <Input id="evidence-reference" required minLength={2} maxLength={64} pattern={"[A-Za-z0-9_.\\-]{2,64}"} value={reference} onChange={(event) => setReference(event.target.value)} />
            </FormField>
          )}
          <FormField id="evidence-type" label="Evidence type">
            <Select id="evidence-type" value={type} onChange={(event) => setType(event.target.value as EvidenceType)}>
              {EVIDENCE_TYPES.map((value) => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}
            </Select>
          </FormField>
          <FormField id="evidence-provenance" label="Synthetic provenance">
            <Select id="evidence-provenance" value={provenance} onChange={(event) => setProvenance(event.target.value as EvidenceProvenance)}>
              {PROVENANCE.map((value) => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}
            </Select>
          </FormField>
          <FormField id="evidence-description" label="Description">
            <textarea id="evidence-description" required minLength={3} maxLength={2000} value={description} onChange={(event) => setDescription(event.target.value)} className="min-h-24 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text-primary" />
          </FormField>
          {!evidence && (
            <label className="flex items-center gap-2 text-xs text-text-secondary">
              <input type="checkbox" checked={integrityHash} onChange={(event) => setIntegrityHash(event.target.checked)} />
              Generate hash from canonical synthetic metadata
            </label>
          )}
          <div className="flex justify-end gap-2 border-t border-border pt-3">
            <Button type="button" variant="secondary" size="sm" onClick={onClose}>Cancel</Button>
            <Button type="submit" size="sm" loading={saving} disabled={description.trim().length < 3 || (!evidence && reference.trim().length < 2)}>
              Save Metadata
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
