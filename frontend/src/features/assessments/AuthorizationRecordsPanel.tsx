import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiClientError, apiClient } from "../../lib/apiClient";
import type { AuthorizationDecision, AuthorizationRead } from "../../types/phase4";
import { useAuth } from "../auth/AuthContext";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { ErrorState } from "../../components/ui/States";
import { PermissionDenied } from "../../components/ui/PermissionDenied";
import { Select } from "../../components/ui/Select";

function isForbidden(error: unknown): boolean {
  return typeof error === "object" && error !== null && "status" in error && error.status === 403;
}

const fieldClass =
  "w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text-primary";

function toIso(value: string): string {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toISOString();
}

const VALIDATION_LOC_MAP: Record<string, string> = {
  authorization_reference: "authorization_reference",
  evidence_reference: "evidence_reference",
  authorized_hostnames: "authorized_hostnames",
  "evidence_metadata.type": "evidence_type",
  "evidence_metadata.sha256": "evidence_sha256",
  authorized_party: "authorized_party",
  purpose: "purpose",
  valid_from: "valid_from",
  valid_until: "valid_until",
};

function parseValidationDetails(error: unknown): {
  fieldErrors: Record<string, string>;
  summaryMessage: string | null;
} {
  if (!(error instanceof ApiClientError) || !Array.isArray(error.details)) {
    return { fieldErrors: {}, summaryMessage: null };
  }
  const fieldErrors: Record<string, string> = {};
  const generalMessages: string[] = [];
  for (const item of error.details) {
    if (!item || typeof item !== "object") continue;
    const rawMsg = typeof (item as { msg?: unknown }).msg === "string"
      ? (item as { msg: string }).msg.replace(/^Value error,\s*/i, "").trim()
      : "";
    if (!rawMsg) continue;
    const loc = Array.isArray((item as { loc?: unknown }).loc)
      ? (item as { loc: unknown[] }).loc
          .filter((part) => part !== "body" && typeof part === "string")
          .map(String)
      : [];
    const mapped =
      VALIDATION_LOC_MAP[loc.join(".")] ??
      VALIDATION_LOC_MAP[loc[0] ?? ""];
    if (mapped) {
      if (!fieldErrors[mapped]) fieldErrors[mapped] = rawMsg;
    } else {
      generalMessages.push(rawMsg);
    }
  }
  return {
    fieldErrors,
    summaryMessage: generalMessages.length ? generalMessages.join(" ") : null,
  };
}

export function AuthorizationRecordsPanel({ assessmentId }: { assessmentId: string }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [reference, setReference] = useState("");
  const [evidenceReference, setEvidenceReference] = useState("");
  const [authorizedHostnames, setAuthorizedHostnames] = useState("");
  const [evidenceType, setEvidenceType] = useState<
    "authorization_letter" | "domain_control" | "contract" | "local_fixture_consent"
  >("authorization_letter");
  const [evidenceSha256, setEvidenceSha256] = useState("");
  const [party, setParty] = useState("");
  const [purpose, setPurpose] = useState("");
  const [validFrom, setValidFrom] = useState("");
  const [validUntil, setValidUntil] = useState("");
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [revokeReasons, setRevokeReasons] = useState<Record<string, string>>({});
  const [actionError, setActionError] = useState<unknown>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const isAdmin = user?.role === "admin";
  const canWrite = user?.role === "analyst";

  const clearFieldError = (field: string) => {
    setFieldErrors((current) => {
      if (!(field in current)) return current;
      const next = { ...current };
      delete next[field];
      return next;
    });
  };

  const query = useQuery({
    queryKey: ["assessment-authorizations", assessmentId],
    queryFn: () => apiClient.listAssessmentAuthorizations(assessmentId),
    enabled: Boolean(assessmentId),
  });
  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: ["assessment-authorizations", assessmentId] });
  const createMutation = useMutation({
    mutationFn: () =>
      apiClient.createAssessmentAuthorization(assessmentId, {
        authorization_reference: reference.trim(),
        evidence_reference: evidenceReference.trim() || undefined,
        authorized_hostnames: evidenceType === "local_fixture_consent"
          ? ["controlled-fixture"]
          : authorizedHostnames
              .split(/[\n,]/)
              .map((hostname) => hostname.trim())
              .filter(Boolean),
        evidence_metadata: {
          type: evidenceType,
          ...(evidenceSha256.trim() ? { sha256: evidenceSha256.trim().toLowerCase() } : {}),
        },
        authorized_party: party.trim(),
        purpose: purpose.trim(),
        valid_from: toIso(validFrom),
        valid_until: toIso(validUntil),
      }),
      onMutate: () => {
        setActionError(null);
        setFieldErrors({});
      },
      onSuccess: async () => {
      setReference("");
      setEvidenceReference("");
      setAuthorizedHostnames("");
      setEvidenceType("authorization_letter");
      setEvidenceSha256("");
      setParty("");
      setPurpose("");
      setValidFrom("");
      setValidUntil("");
      setActionError(null);
      setFieldErrors({});
      await refresh();
    },
    onError: (err) => {
      setActionError(err);
      const parsed = parseValidationDetails(err);
      setFieldErrors(parsed.fieldErrors);
    },
  });
  const reviewMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: AuthorizationDecision }) =>
      apiClient.reviewAuthorization(id, {
        decision,
        review_note: (reviewNotes[id] ?? "").trim(),
        ownership_verification: decision === "approve" ? "verified" : "rejected",
      }),
    onSuccess: async () => {
      setActionError(null);
      await refresh();
    },
    onError: setActionError,
  });
  const revokeMutation = useMutation({
    mutationFn: (id: string) =>
      apiClient.revokeAuthorization(id, { reason: (revokeReasons[id] ?? "").trim() }),
    onSuccess: async () => {
      setActionError(null);
      await refresh();
    },
    onError: setActionError,
  });

  if (query.isLoading) {
    return <Card><CardContent><p role="status" className="text-xs text-text-secondary">Loading authorization records...</p></CardContent></Card>;
  }
  if (isForbidden(query.error)) {
    return <PermissionDenied message="Your role cannot view authorization records." />;
  }
  if (query.isError) {
    return <ErrorState title="Authorization Records Unavailable" message={query.error.message} onRetry={() => query.refetch()} />;
  }

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Authorization Records</CardTitle>
          <p className="mt-1 text-xs text-text-secondary">
            Analysts create authorization records; a different administrator independently reviews
            them and may revoke them. Local-fixture consent is restricted to the built-in fixture
            and does not authorize external hosts. Store evidence identifiers and metadata only;
            uploads are not enabled.
          </p>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {actionError ? (
          isForbidden(actionError) ? <PermissionDenied message="Your role cannot perform this authorization action." /> :
            <ErrorState
              title="Authorization Action Failed"
              message={
                parseValidationDetails(actionError).summaryMessage ??
                (actionError instanceof Error ? actionError.message : "Request failed.")
              }
            />
        ) : null}
        {canWrite && (
          <form
            className="grid gap-3 rounded-md border border-border bg-surface p-3 sm:grid-cols-2"
            onSubmit={(event) => {
              event.preventDefault();
              createMutation.mutate();
            }}
          >
            <label className="space-y-1 text-xs text-text-secondary">
              Authorization reference
              <input className={fieldClass} required maxLength={120} value={reference} onChange={(event) => { clearFieldError("authorization_reference"); setReference(event.target.value); }} />
              {fieldErrors.authorization_reference && <p role="alert" className="text-[11px] text-status-danger">{fieldErrors.authorization_reference}</p>}
            </label>
            <label className="space-y-1 text-xs text-text-secondary">
              Evidence reference (identifier only)
              <input className={fieldClass} required maxLength={120} pattern="[A-Za-z0-9][A-Za-z0-9._:\x2d]{2,119}" value={evidenceReference} onChange={(event) => { clearFieldError("evidence_reference"); setEvidenceReference(event.target.value); }} />
              {fieldErrors.evidence_reference && <p role="alert" className="text-[11px] text-status-danger">{fieldErrors.evidence_reference}</p>}
            </label>
            <label className="space-y-1 text-xs text-text-secondary">
              Evidence type
              <Select value={evidenceType} onChange={(event) => { clearFieldError("evidence_type"); clearFieldError("authorized_hostnames"); setEvidenceType(event.target.value as typeof evidenceType); }}>
                <option value="authorization_letter">Authorization letter</option>
                <option value="domain_control">Domain control</option>
                <option value="contract">Contract</option>
                <option value="local_fixture_consent">Built-in local fixture consent</option>
              </Select>
              {fieldErrors.evidence_type && <p role="alert" className="text-[11px] text-status-danger">{fieldErrors.evidence_type}</p>}
            </label>
            <label className="space-y-1 text-xs text-text-secondary">
              {evidenceType === "local_fixture_consent"
                ? "Fixed local fixture hostname"
                : "Authorized hostnames (comma- or newline-separated)"}
              {evidenceType === "local_fixture_consent" ? (
                <div className={`${fieldClass} font-mono`}>controlled-fixture</div>
              ) : (
                <textarea
                  className={`${fieldClass} min-h-16 font-mono`}
                  required
                  value={authorizedHostnames}
                  onChange={(event) => { clearFieldError("authorized_hostnames"); setAuthorizedHostnames(event.target.value); }}
                  placeholder="app.example.org"
                />
              )}
              {fieldErrors.authorized_hostnames && <p role="alert" className="text-[11px] text-status-danger">{fieldErrors.authorized_hostnames}</p>}
            </label>
            <label className="space-y-1 text-xs text-text-secondary sm:col-span-2">
              Evidence SHA-256 (optional)
              <input
                className={fieldClass}
                value={evidenceSha256}
                onChange={(event) => { clearFieldError("evidence_sha256"); setEvidenceSha256(event.target.value); }}
                pattern="[A-Fa-f0-9]{64}"
                maxLength={64}
                placeholder="64 hexadecimal characters"
              />
              {fieldErrors.evidence_sha256 && <p role="alert" className="text-[11px] text-status-danger">{fieldErrors.evidence_sha256}</p>}
            </label>
            <label className="space-y-1 text-xs text-text-secondary">
              Authorized party
              <input className={fieldClass} required maxLength={160} value={party} onChange={(event) => { clearFieldError("authorized_party"); setParty(event.target.value); }} />
              {fieldErrors.authorized_party && <p role="alert" className="text-[11px] text-status-danger">{fieldErrors.authorized_party}</p>}
            </label>
            <label className="space-y-1 text-xs text-text-secondary sm:col-span-2">
              Purpose
              <textarea className={`${fieldClass} min-h-16`} required maxLength={1000} value={purpose} onChange={(event) => { clearFieldError("purpose"); setPurpose(event.target.value); }} />
              {fieldErrors.purpose && <p role="alert" className="text-[11px] text-status-danger">{fieldErrors.purpose}</p>}
            </label>
            <label className="space-y-1 text-xs text-text-secondary">
              Valid from
              <input className={fieldClass} type="datetime-local" required value={validFrom} onChange={(event) => { clearFieldError("valid_from"); setValidFrom(event.target.value); }} />
              {fieldErrors.valid_from && <p role="alert" className="text-[11px] text-status-danger">{fieldErrors.valid_from}</p>}
            </label>
            <label className="space-y-1 text-xs text-text-secondary">
              Valid until
              <input className={fieldClass} type="datetime-local" required value={validUntil} onChange={(event) => { clearFieldError("valid_until"); setValidUntil(event.target.value); }} />
              {fieldErrors.valid_until && <p role="alert" className="text-[11px] text-status-danger">{fieldErrors.valid_until}</p>}
            </label>
            <div className="sm:col-span-2">
              <Button
                size="sm"
                loading={createMutation.isPending}
                disabled={
                  !reference.trim() || !evidenceReference.trim() || !party.trim() ||
                  !purpose.trim() ||
                  (evidenceType !== "local_fixture_consent" && !authorizedHostnames.trim()) ||
                  (Boolean(evidenceSha256.trim()) && !/^[a-fA-F0-9]{64}$/.test(evidenceSha256.trim()))
                }
              >
                Add pending record
              </Button>
            </div>
          </form>
        )}
        {query.data?.length ? query.data.map((record: AuthorizationRead) => (
          <AuthorizationCard
            key={record.id}
            record={record}
            isAdmin={isAdmin}
            note={reviewNotes[record.id] ?? ""}
            onNoteChange={(note) => setReviewNotes((current) => ({ ...current, [record.id]: note }))}
            busy={reviewMutation.isPending}
            revokeReason={revokeReasons[record.id] ?? ""}
            revokeBusy={revokeMutation.isPending}
            onReview={(decision) => reviewMutation.mutate({ id: record.id, decision })}
            onRevoke={() => revokeMutation.mutate(record.id)}
            onRevokeReasonChange={(reason) => setRevokeReasons((current) => ({ ...current, [record.id]: reason }))}
          />
        )) : (
          <p className="rounded border border-dashed border-border p-4 text-xs text-text-secondary">
            No authorization records have been added to this assessment.
          </p>
        )}
        {!canWrite && <Badge>{isAdmin ? "Admin Review Only" : "Read-Only (Viewer)"}</Badge>}
      </CardContent>
    </Card>
  );
}

function AuthorizationCard({
  record,
  isAdmin,
  note,
  onNoteChange,
  busy,
  revokeReason,
  revokeBusy,
  onReview,
  onRevoke,
  onRevokeReasonChange,
}: {
  record: AuthorizationRead;
  isAdmin: boolean;
  note: string;
  onNoteChange: (value: string) => void;
  busy: boolean;
  revokeReason: string;
  revokeBusy: boolean;
  onReview: (decision: AuthorizationDecision) => void;
  onRevoke: () => void;
  onRevokeReasonChange: (value: string) => void;
}) {
  const pending = record.status === "pending";
  return (
    <div className="rounded-md border border-border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-mono text-xs font-medium">{record.authorization_reference}</p>
        <Badge>{record.status ?? "unknown"}</Badge>
      </div>
      <div className="mt-2 grid gap-2 text-xs text-text-secondary sm:grid-cols-2">
        <p><span className="text-text-muted">Authorized party:</span> {record.authorized_party}</p>
        <p><span className="text-text-muted">Evidence reference:</span> {record.evidence_reference ?? "Not supplied"}</p>
        <p><span className="text-text-muted">Authorized hostnames:</span> <span className="font-mono">{record.authorized_hostnames.join(", ")}</span></p>
        <p><span className="text-text-muted">Evidence type:</span> {record.evidence_metadata?.type ?? "Not supplied"}</p>
        <p><span className="text-text-muted">Evidence SHA-256:</span> <span className="font-mono">{record.evidence_metadata?.sha256 ?? "Not supplied"}</span></p>
        <p><span className="text-text-muted">Ownership verification:</span> <Badge>{record.ownership_verification_status}</Badge></p>
        <p><span className="text-text-muted">Validity:</span> {record.valid_from ? new Date(record.valid_from).toLocaleString() : "—"} – {record.valid_until ? new Date(record.valid_until).toLocaleString() : "—"}</p>
        <p className="sm:col-span-2"><span className="text-text-muted">Purpose:</span> {record.purpose}</p>
      </div>
      {isAdmin && pending && (
        <div className="mt-3 space-y-2 border-t border-border pt-3">
          <p className="text-xs text-text-secondary">
            {record.evidence_metadata?.type === "local_fixture_consent"
              ? "Approve only after verifying the built-in fixture reference and active scope. This consent does not authorize external hosts."
              : "Approve only after independently verifying ownership; approval marks ownership verified. Reject marks the ownership claim rejected."}
          </p>
          <label className="block space-y-1 text-xs text-text-secondary">
            Review rationale (minimum 10 characters)
            <textarea className={`${fieldClass} min-h-16`} minLength={10} maxLength={1000} value={note} onChange={(event) => onNoteChange(event.target.value)} />
          </label>
          <div className="flex gap-2">
            <Button size="sm" loading={busy} disabled={note.trim().length < 10} onClick={() => onReview("approve")}>Approve record</Button>
            <Button size="sm" variant="danger" loading={busy} disabled={note.trim().length < 10} onClick={() => onReview("reject")}>Reject record</Button>
          </div>
        </div>
      )}
      {isAdmin && (record.status === "pending" || record.status === "approved") && (
        <div className="mt-3 space-y-2 border-t border-border pt-3">
          <label className="block space-y-1 text-xs text-text-secondary">
            Revocation reason (minimum 10 characters)
            <textarea className={`${fieldClass} min-h-16`} minLength={10} maxLength={1000} value={revokeReason} onChange={(event) => onRevokeReasonChange(event.target.value)} />
          </label>
          <Button size="sm" variant="danger" loading={revokeBusy} disabled={revokeReason.trim().length < 10} onClick={onRevoke}>Revoke record</Button>
        </div>
      )}
    </div>
  );
}
