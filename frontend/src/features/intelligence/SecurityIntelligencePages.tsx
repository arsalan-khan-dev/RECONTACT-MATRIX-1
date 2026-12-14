import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "../../lib/apiClient";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { ErrorState } from "../../components/ui/States";
import { PermissionDenied } from "../../components/ui/PermissionDenied";
import { useAuth } from "../auth/AuthContext";
import type {
  AuthorizationRead,
  FindingImportPayload,
  ReviewDecision,
  ReviewItemRead,
} from "../../types/phase4";

const fieldClass =
  "w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text-primary";

function isForbidden(error: unknown): boolean {
  return typeof error === "object" && error !== null && "status" in error && error.status === 403;
}

function isImportRecords(value: unknown): value is FindingImportPayload["records"] {
  if (!Array.isArray(value)) return false;
  return value.every((record) => {
    if (typeof record !== "object" || record === null) return false;
    const item = record as Record<string, unknown>;
    return (
      typeof item.source_record_id === "string" &&
      typeof item.title === "string" &&
      typeof item.category === "string" &&
      ["critical", "high", "medium", "low", "info"].includes(String(item.severity)) &&
      typeof item.affected_component === "string" &&
      typeof item.description === "string" &&
      typeof item.remediation_guidance === "string" &&
      (item.cvss_vector === undefined || typeof item.cvss_vector === "string") &&
      (item.confidence === undefined || ["tentative", "firm", "confirmed"].includes(String(item.confidence))) &&
      typeof item.confidence_basis === "string" &&
      (item.evidence === undefined || (
        Array.isArray(item.evidence) &&
        item.evidence.every((evidence) =>
          typeof evidence === "object" &&
          evidence !== null &&
          typeof evidence.evidence_reference === "string" &&
          ["synthetic_observation", "configuration_note", "header_snapshot", "schema_reference"].includes(String(evidence.evidence_type)) &&
          typeof evidence.description === "string"
        )
      ))
    );
  });
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "The request failed.";
}

export function SecurityIntelligencePage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [assessmentId, setAssessmentId] = useState("");
  const [origin, setOrigin] = useState<"synthetic_fixture" | "authorized_import">("synthetic_fixture");
  const [sourceName, setSourceName] = useState("");
  const [authorizationId, setAuthorizationId] = useState("");
  const [recordsJson, setRecordsJson] = useState('[\n  {\n    "source_record_id": "fixture-001",\n    "title": "Example finding",\n    "category": "configuration",\n    "severity": "medium",\n    "affected_component": "example service",\n    "description": "Synthetic fixture description.",\n    "remediation_guidance": "Review the configured security control.",\n    "confidence": "tentative",\n    "confidence_basis": "Synthetic fixture record."\n  }\n]');
  const [parseError, setParseError] = useState("");
  const [resultMessage, setResultMessage] = useState("");
  const canWrite = user?.role === "admin" || user?.role === "analyst";

  const assessmentsQuery = useQuery({
    queryKey: ["assessments", "intelligence"],
    queryFn: () => apiClient.listAssessments({ limit: 100 }),
  });
  const authorizationQuery = useQuery({
    queryKey: ["assessment-authorizations", assessmentId],
    queryFn: () => apiClient.listAssessmentAuthorizations(assessmentId),
    enabled: Boolean(assessmentId),
  });
  const importMutation = useMutation({
    mutationFn: (payload: FindingImportPayload) => apiClient.createFindingImportBatch(payload),
    onSuccess: async (batch) => {
      setParseError("");
      setResultMessage(
        `Import ${batch.id}: ${batch.created_count ?? 0} findings created, ${batch.linked_count ?? 0} linked.`,
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["findings"] }),
        queryClient.invalidateQueries({ queryKey: ["risk-summary"] }),
        queryClient.invalidateQueries({ queryKey: ["assessment-summary", assessmentId] }),
      ]);
    },
  });
  const geminiSummaryMutation = useMutation({
    mutationFn: (id: string) => apiClient.createGeminiAssessmentSummary(id),
  });

  const selectedAssessment = assessmentsQuery.data?.items.find((item) => item.id === assessmentId);
  const importable = selectedAssessment && !["completed", "cancelled"].includes(selectedAssessment.status);
  const authorizations = authorizationQuery.data?.filter((item) => item.status === "approved") ?? [];

  function submitImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setParseError("");
    setResultMessage("");
    let records: unknown;
    try {
      records = JSON.parse(recordsJson);
    } catch {
      setParseError("Records must be valid JSON.");
      return;
    }
    if (!isImportRecords(records)) {
      setParseError("Provide an array of finding records matching the documented structured fields.");
      return;
    }
    const payload: FindingImportPayload = {
      assessment_id: assessmentId,
      origin,
      source_name: sourceName.trim(),
      ...(origin === "authorized_import" ? { authorization_id: authorizationId } : {}),
      records,
    };
    importMutation.mutate(payload);
  }

  if (assessmentsQuery.isLoading) {
    return <p role="status" className="py-8 text-center text-sm text-text-secondary">Loading assessment records...</p>;
  }
  if (isForbidden(assessmentsQuery.error)) {
    return <PermissionDenied message="Your role cannot access assessment records." />;
  }
  if (assessmentsQuery.isError) {
    return <ErrorState title="Assessments Unavailable" message={errorMessage(assessmentsQuery.error)} onRetry={() => assessmentsQuery.refetch()} />;
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-text-primary">Security Intelligence</h1>
        <p className="mt-1 text-xs text-text-secondary">Bounded structured records, source lineage, and server-calculated CVSS 3.1.</p>
      </div>
      <p className="rounded-lg border border-border bg-surface px-4 py-3 text-xs text-text-secondary">
        Imports are offline and record-only. Do not include credentials, cookies, personal data, raw HTTP messages, binary evidence, or target instructions. Authorized imports require an approved, currently valid authorization record.
      </p>
      {canWrite ? (
        <Card>
          <CardHeader><div><CardTitle>Import Finding Records</CardTitle><p className="mt-1 text-xs text-text-secondary">Use validated JSON metadata only. The batch is not an execution request.</p></div></CardHeader>
          <CardContent>
            <form className="space-y-4" onSubmit={submitImport}>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="space-y-1 text-xs text-text-secondary">
                  Assessment
                  <select className={fieldClass} required value={assessmentId} onChange={(event) => { setAssessmentId(event.target.value); setAuthorizationId(""); }}>
                    <option value="">Select assessment</option>
                    {assessmentsQuery.data?.items.map((assessment) => (
                      <option key={assessment.id} value={assessment.id} disabled={["completed", "cancelled"].includes(assessment.status)}>
                        {assessment.name} ({assessment.status})
                      </option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1 text-xs text-text-secondary">
                  Provenance
                  <select className={fieldClass} value={origin} onChange={(event) => { setOrigin(event.target.value as typeof origin); setAuthorizationId(""); }}>
                    <option value="synthetic_fixture">Synthetic fixture</option>
                    <option value="authorized_import">Authorized import</option>
                  </select>
                </label>
                <label className="space-y-1 text-xs text-text-secondary">
                  Source name
                  <input className={fieldClass} required minLength={2} maxLength={80} value={sourceName} onChange={(event) => setSourceName(event.target.value)} />
                </label>
                {origin === "authorized_import" && (
                  <label className="space-y-1 text-xs text-text-secondary">
                    Approved authorization record
                    <select className={fieldClass} required value={authorizationId} onChange={(event) => setAuthorizationId(event.target.value)} disabled={authorizationQuery.isLoading || !authorizations.length}>
                      <option value="">Select approved record</option>
                      {authorizations.map((item: AuthorizationRead) => (
                        <option key={item.id} value={item.id}>{item.authorization_reference} — valid until {item.valid_until ? new Date(item.valid_until).toLocaleDateString() : "unknown"}</option>
                      ))}
                    </select>
                  </label>
                )}
              </div>
              {authorizationQuery.isError && <ErrorState title="Authorization Records Unavailable" message={errorMessage(authorizationQuery.error)} onRetry={() => authorizationQuery.refetch()} />}
              {authorizationQuery.isSuccess && origin === "authorized_import" && authorizations.length === 0 && (
                <p className="text-xs text-status-medium">No approved authorization record is available for this assessment.</p>
              )}
              <label className="block space-y-1 text-xs text-text-secondary">
                Structured finding records (JSON array)
                <textarea className={`${fieldClass} min-h-72 font-mono text-xs`} required value={recordsJson} onChange={(event) => setRecordsJson(event.target.value)} />
              </label>
              {parseError && <p role="alert" className="text-xs text-status-critical">{parseError}</p>}
              {importMutation.isError && (
                isForbidden(importMutation.error) ? <PermissionDenied message="Your role cannot import finding records." /> :
                  <ErrorState title="Import Failed" message={errorMessage(importMutation.error)} />
              )}
              {resultMessage && <p role="status" className="text-xs text-status-success">{resultMessage}</p>}
              <Button size="sm" loading={importMutation.isPending} disabled={!assessmentId || !importable || !sourceName.trim() || (origin === "authorized_import" && !authorizationId)}>
                Import structured records
              </Button>
            </form>
          </CardContent>
        </Card>
      ) : (
        <PermissionDenied message="Only analysts and administrators may import finding records." />
      )}
      <Card>
        <CardHeader><CardTitle>Processing Guarantees</CardTitle></CardHeader>
        <CardContent className="grid gap-3 text-xs text-text-secondary sm:grid-cols-2">
          <p>Source IDs are idempotent within an assessment and source. Normalized fingerprints link duplicate records without merging across provenance classes.</p>
          <p>CVSS v3.1 base scores are calculated server-side from canonical vectors. Confidence is recorded independently and does not change the CVSS score.</p>
          <p>Only sanitized structured metadata is persisted; request bodies and original JSON are not retained. Imported text that resembles raw HTTP messages or sensitive headers is rejected.</p>
          <p>Authorization records support governance and traceability only. This application currently does not contact assessment targets.</p>
        </CardContent>
      </Card>
      {canWrite && selectedAssessment && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Gemini Assessment Summary</CardTitle>
              <p className="mt-1 text-xs text-text-secondary">Summarizes only the selected assessment and its existing findings. It does not initiate or approve an assessment.</p>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            {geminiSummaryMutation.isError && <ErrorState title="Gemini Unavailable" message={errorMessage(geminiSummaryMutation.error)} />}
            {geminiSummaryMutation.data?.assessment_id === selectedAssessment.id && (
              <>
                <p role="status" className="text-xs text-text-secondary">
                  Gemini response ready for {geminiSummaryMutation.data.finding_count} recorded findings.
                </p>
                <section className="rounded border border-border p-3">
                  <h3 className="text-xs font-medium text-text-primary">Existing assessment records</h3>
                  <pre className="mt-2 whitespace-pre-wrap break-words text-xs text-text-secondary">{JSON.stringify(geminiSummaryMutation.data.source_records, null, 2)}</pre>
                </section>
                <section className="rounded border border-brand/30 bg-brand/5 p-3">
                  <h3 className="text-xs font-medium text-text-primary">Gemini-generated summary</h3>
                  <p className="mt-1 text-xs text-text-secondary">{geminiSummaryMutation.data.explanation_notice}</p>
                  <dl className="mt-3 space-y-2 text-xs text-text-secondary">
                    {([
                      ["summary", geminiSummaryMutation.data.summary],
                      ["explanation", geminiSummaryMutation.data.explanation],
                      ["severity explanation", geminiSummaryMutation.data.severity_explanation],
                      ["suggested remediation", geminiSummaryMutation.data.suggested_remediation],
                      ["assessment summary", geminiSummaryMutation.data.assessment_summary],
                    ] as const).map(([label, value]) => (
                      <div key={label}>
                        <dt className="font-medium text-text-primary">{label}</dt>
                        <dd className="mt-0.5 whitespace-pre-wrap">{value}</dd>
                      </div>
                    ))}
                  </dl>
                </section>
              </>
            )}
            <Button
              size="sm"
              loading={geminiSummaryMutation.isPending}
              onClick={() => geminiSummaryMutation.mutate(selectedAssessment.id)}
            >
              Generate Gemini summary
            </Button>
          </CardContent>
        </Card>
      )}
      <Link to="/reviews" className="text-xs text-brand hover:underline">Open the human finding review queue</Link>
    </div>
  );
}

export function FindingReviewQueuePage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const isAdmin = user?.role === "admin";
  const [rationales, setRationales] = useState<Record<string, string>>({});
  const [actionError, setActionError] = useState<unknown>(null);
  const query = useQuery({
    queryKey: ["review-items", "pending"],
    queryFn: () => apiClient.listReviewItems({ status: "pending", limit: 100 }),
  });
  const decisionMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: ReviewDecision }) =>
      apiClient.decideReviewItem(id, { decision, rationale: (rationales[id] ?? "").trim() }),
    onSuccess: async () => {
      setActionError(null);
      await queryClient.invalidateQueries({ queryKey: ["review-items"] });
    },
    onError: setActionError,
  });

  if (query.isLoading) {
    return <p role="status" className="py-8 text-center text-sm text-text-secondary">Loading review queue...</p>;
  }
  if (isForbidden(query.error)) {
    return <PermissionDenied message="Your role cannot view review items." />;
  }
  if (query.isError) {
    return <ErrorState title="Review Queue Unavailable" message={errorMessage(query.error)} onRetry={() => query.refetch()} />;
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-text-primary">Finding Review Queue</h1>
        <p className="mt-1 text-xs text-text-secondary">Decisions are audit-logged review records only and never execute actions.</p>
      </div>
      {actionError ? (
        isForbidden(actionError) ? <PermissionDenied message="Only an eligible administrator may decide this review item." /> :
          <ErrorState title="Review Decision Failed" message={errorMessage(actionError)} />
      ) : null}
      {!(query.data?.items.length ?? 0) ? (
        <Card><CardContent><p className="text-sm text-text-secondary">There are no pending review items.</p></CardContent></Card>
      ) : query.data?.items.map((item: ReviewItemRead) => (
        <Card key={item.id}>
          <CardHeader>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>{item.recommendation_type?.replaceAll("_", " ") ?? "Review recommendation"}</CardTitle>
              <Badge>{item.status ?? "pending"}</Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <p className="whitespace-pre-wrap text-sm text-text-primary">{item.summary}</p>
            {item.finding_id && <Link className="text-xs text-brand hover:underline" to={`/findings/${item.finding_id}`}>View finding</Link>}
            {isAdmin ? (
              <>
                <label className="block space-y-1 text-xs text-text-secondary">
                  Decision rationale (minimum 10 characters)
                  <textarea className={`${fieldClass} min-h-20`} minLength={10} maxLength={2000} value={rationales[item.id] ?? ""} onChange={(event) => setRationales((current) => ({ ...current, [item.id]: event.target.value }))} />
                </label>
                <div className="flex gap-2">
                  <Button size="sm" disabled={(rationales[item.id] ?? "").trim().length < 10} loading={decisionMutation.isPending} onClick={() => decisionMutation.mutate({ id: item.id, decision: "approve" })}>Approve record</Button>
                  <Button size="sm" variant="danger" disabled={(rationales[item.id] ?? "").trim().length < 10} loading={decisionMutation.isPending} onClick={() => decisionMutation.mutate({ id: item.id, decision: "reject" })}>Reject record</Button>
                </div>
              </>
            ) : <Badge>Read-only review queue</Badge>}
          </CardContent>
        </Card>
      ))}
      {!isAdmin && <p className="text-xs text-text-muted">Viewer and analyst roles can review queue records but only an administrator can decide them.</p>}
    </div>
  );
}
