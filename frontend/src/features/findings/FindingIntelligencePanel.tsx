import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "../../lib/apiClient";
import type { FindingConfidence, FindingScoreRead, IntelligenceRunRead, ReviewRecommendation } from "../../types/phase4";
import { useAuth } from "../auth/AuthContext";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { ErrorState } from "../../components/ui/States";
import { PermissionDenied } from "../../components/ui/PermissionDenied";

const fieldClass =
  "w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text-primary";

function isForbidden(error: unknown): boolean {
  return typeof error === "object" && error !== null && "status" in error && error.status === 403;
}

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "The request failed.";
}

function resultRecord(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null ? value as Record<string, unknown> : null;
}

export function FindingIntelligencePanel({ findingId }: { findingId: string }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const canWrite = user?.role === "admin" || user?.role === "analyst";
  const isAdmin = user?.role === "admin";
  const [vector, setVector] = useState("");
  const [confidence, setConfidence] = useState<FindingConfidence>("tentative");
  const [basis, setBasis] = useState("");
  const [recommendation, setRecommendation] = useState<ReviewRecommendation>("manual_review");
  const [summary, setSummary] = useState("");
  const [actionError, setActionError] = useState<unknown>(null);
  const [geminiError, setGeminiError] = useState<unknown>(null);

  const scoresQuery = useQuery({
    queryKey: ["finding-scores", findingId],
    queryFn: () => apiClient.getFindingScores(findingId),
    enabled: Boolean(findingId),
  });
  const runsQuery = useQuery({
    queryKey: ["finding-intelligence-runs", findingId],
    queryFn: () => apiClient.listFindingIntelligenceRuns(findingId),
    enabled: Boolean(findingId),
  });
  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["finding-scores", findingId] }),
      queryClient.invalidateQueries({ queryKey: ["finding-intelligence-runs", findingId] }),
      queryClient.invalidateQueries({ queryKey: ["review-items"] }),
    ]);
  };
  const scoreMutation = useMutation({
    mutationFn: () => apiClient.createFindingScore(findingId, {
      vector: vector.trim(),
      confidence,
      confidence_basis: basis.trim(),
    }),
    onSuccess: async () => {
      setVector("");
      setBasis("");
      setActionError(null);
      await refresh();
    },
    onError: setActionError,
  });
  const advisoryMutation = useMutation({
    mutationFn: () => apiClient.createFindingIntelligenceRun(findingId),
    onSuccess: async () => { setActionError(null); await refresh(); },
    onError: setActionError,
  });
  const geminiMutation = useMutation({
    mutationFn: () => apiClient.createGeminiFindingAssistance(findingId),
    onSuccess: async () => { setGeminiError(null); await refresh(); },
    onError: setGeminiError,
  });
  const reviewMutation = useMutation({
    mutationFn: (run?: IntelligenceRunRead) => apiClient.createFindingReviewItem(findingId, {
      recommendation_type: recommendation,
      summary: summary.trim(),
      ...(run ? { intelligence_run_id: run.id } : {}),
    }),
    onSuccess: async () => {
      setSummary("");
      setActionError(null);
      await refresh();
    },
    onError: setActionError,
  });

  const queryError = scoresQuery.error ?? runsQuery.error;
  if (isForbidden(queryError)) {
    return <PermissionDenied message="Your role cannot view finding intelligence records." />;
  }
  if (scoresQuery.isError || runsQuery.isError) {
    return <ErrorState title="Finding Intelligence Unavailable" message={errorText(queryError)} onRetry={() => { void scoresQuery.refetch(); void runsQuery.refetch(); }} />;
  }
  const latestRun = runsQuery.data?.[0];

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>CVSS, Confidence & AI Assistance</CardTitle>
          <p className="mt-1 text-xs text-text-secondary">Gemini explains only existing finding, assessment, and evidence records. Recorded source data remains separate from generated interpretation.</p>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {actionError ? (
          isForbidden(actionError) ? <PermissionDenied message="Your role cannot perform this intelligence action." /> :
            <ErrorState title="Intelligence Action Failed" message={errorText(actionError)} />
        ) : null}
        {canWrite && (
          <form className="grid gap-3 sm:grid-cols-2" onSubmit={(event) => { event.preventDefault(); scoreMutation.mutate(); }}>
            <label className="space-y-1 text-xs text-text-secondary sm:col-span-2">
              CVSS v3.1 vector
              <input className={`${fieldClass} font-mono`} required minLength={20} maxLength={100} placeholder="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H" value={vector} onChange={(event) => setVector(event.target.value)} />
            </label>
            <label className="space-y-1 text-xs text-text-secondary">
              Confidence
              <select className={fieldClass} value={confidence} onChange={(event) => setConfidence(event.target.value as FindingConfidence)}>
                <option value="tentative">Tentative</option>
                <option value="firm">Firm</option>
                <option value="confirmed" disabled={!isAdmin}>Confirmed (admin only)</option>
              </select>
            </label>
            <label className="space-y-1 text-xs text-text-secondary">
              Confidence basis
              <input className={fieldClass} required minLength={5} maxLength={1000} value={basis} onChange={(event) => setBasis(event.target.value)} />
            </label>
            <div className="sm:col-span-2">
              <Button size="sm" loading={scoreMutation.isPending} disabled={!vector.trim() || basis.trim().length < 5}>Calculate and save score</Button>
            </div>
          </form>
        )}
        {scoresQuery.isLoading ? <p role="status" className="text-xs text-text-secondary">Loading CVSS scores...</p> :
          scoresQuery.data?.length ? (
            <div className="space-y-2">
              <h3 className="text-xs font-medium text-text-muted">Score history</h3>
              {scoresQuery.data.map((score: FindingScoreRead) => (
                <div key={score.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-surface p-3 text-xs">
                  <span className="font-mono">{score.vector}</span>
                  <span className="flex items-center gap-2"><Badge>{score.cvss_version} · {score.cvss_score}</Badge><Badge>{score.cvss_severity}</Badge><Badge>{score.confidence}</Badge></span>
                </div>
              ))}
            </div>
          ) : <p className="text-xs text-text-secondary">No CVSS/confidence assessments have been recorded.</p>}
        <div className="border-t border-border pt-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div><h3 className="text-xs font-medium text-text-primary">Finding explanation</h3><p className="mt-1 text-xs text-text-secondary">Gemini requests are advisory only; they cannot run scans or change assessments.</p></div>
            {canWrite && <div className="flex flex-wrap gap-2">
              <Button size="sm" loading={geminiMutation.isPending} onClick={() => geminiMutation.mutate()}>Generate Gemini assistance</Button>
              <Button size="sm" variant="secondary" loading={advisoryMutation.isPending} onClick={() => advisoryMutation.mutate()}>Generate local advisory</Button>
            </div>}
          </div>
          {geminiError ? <div className="mt-3"><ErrorState title="Gemini Unavailable" message={errorText(geminiError)} /></div> : null}
          {runsQuery.isLoading ? <p role="status" className="mt-3 text-xs text-text-secondary">Loading advisory records...</p> :
            runsQuery.data?.length ? (
              <div className="mt-3 space-y-3">
                {runsQuery.data.map((run: IntelligenceRunRead) => {
                  const result = resultRecord(run.result);
                  return (
                    <div key={run.id} className="rounded border border-border bg-surface p-3">
                      <div className="flex flex-wrap justify-between gap-2 text-xs"><span>{run.provider}</span><Badge tone="info">{run.status ?? "Advisory only"}</Badge></div>
                      {run.provider === "google-gemini" && result ? (
                        <div className="mt-3 space-y-3">
                          <section className="rounded border border-border p-3">
                            <h4 className="text-xs font-medium text-text-primary">Existing source records</h4>
                            <pre className="mt-2 whitespace-pre-wrap break-words text-xs text-text-secondary">{JSON.stringify(result.source_records, null, 2)}</pre>
                          </section>
                          <section className="rounded border border-brand/30 bg-brand/5 p-3">
                            <h4 className="text-xs font-medium text-text-primary">Gemini-generated explanation</h4>
                            <p className="mt-1 text-xs text-text-secondary">{String(result.explanation_notice ?? "AI-generated; not independently verified.")}</p>
                            <dl className="mt-3 space-y-2 text-xs text-text-secondary">
                              {(["summary", "explanation", "severity_explanation", "suggested_remediation", "assessment_summary"] as const).map((field) => (
                                <div key={field}>
                                  <dt className="font-medium capitalize text-text-primary">{field.replaceAll("_", " ")}</dt>
                                  <dd className="mt-0.5 whitespace-pre-wrap">{String(result[field] ?? "")}</dd>
                                </div>
                              ))}
                            </dl>
                          </section>
                        </div>
                      ) : (
                        <pre className="mt-2 whitespace-pre-wrap break-words text-xs text-text-secondary">{JSON.stringify(run.result, null, 2)}</pre>
                      )}
                      {canWrite && run.id === latestRun?.id && (
                        <div className="mt-3 space-y-2 border-t border-border pt-3">
                          <label className="block space-y-1 text-xs text-text-secondary">
                            Create a human-review item linked to this advisory
                            <select className={fieldClass} value={recommendation} onChange={(event) => setRecommendation(event.target.value as ReviewRecommendation)}>
                              <option value="manual_review">Manual review</option>
                              <option value="consider_remediation">Consider remediation</option>
                              <option value="collect_synthetic_evidence">Collect synthetic evidence</option>
                            </select>
                          </label>
                          <textarea className={`${fieldClass} min-h-16`} minLength={5} maxLength={1000} placeholder="Summarize the recommendation for human review" value={summary} onChange={(event) => setSummary(event.target.value)} />
                          <Button size="sm" disabled={summary.trim().length < 5} loading={reviewMutation.isPending} onClick={() => reviewMutation.mutate(run)}>Submit for human review</Button>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            ) : <p className="mt-3 text-xs text-text-secondary">No advisory runs have been recorded.</p>}
        </div>
        {!canWrite && <Badge>Read-Only (Viewer)</Badge>}
      </CardContent>
    </Card>
  );
}
