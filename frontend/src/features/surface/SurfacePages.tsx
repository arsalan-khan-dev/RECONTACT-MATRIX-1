import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { FormField, Input } from "../../components/ui/FormField";
import { PermissionDenied } from "../../components/ui/PermissionDenied";
import { Select } from "../../components/ui/Select";
import { EmptyState, ErrorState, LoadingSpinner } from "../../components/ui/States";
import { apiClient } from "../../lib/apiClient";
import { useAuth } from "../auth/AuthContext";

function isJsonObject(value: string) {
  try {
    const parsed: unknown = JSON.parse(value);
    return typeof parsed === "object" && parsed !== null && !Array.isArray(parsed);
  } catch {
    return false;
  }
}

function useTargets() {
  return useQuery({
    queryKey: ["targets", "surface"],
    queryFn: () => apiClient.listTargets({ limit: 100 }),
  });
}

function SyntheticAssetInventoryPage({ title }: { title: string }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const targets = useTargets();
  const [targetId, setTargetId] = useState("");
  const [sourceName, setSourceName] = useState("lab-fixture");
  const [document, setDocument] = useState(
    '{"schema_version":1,"assets":[{"source_record_id":"web-1","name":"Synthetic Web App","asset_kind":"web_application","description":"Fixture-only sample application"}]}',
  );
  const selectedTarget = targetId || targets.data?.items[0]?.id || "";
  const assets = useQuery({
    queryKey: ["synthetic-assets", selectedTarget],
    queryFn: () => apiClient.listAssets(selectedTarget),
    enabled: Boolean(selectedTarget),
  });
  const mutation = useMutation({
    mutationFn: () =>
      apiClient.importAssetFixture(selectedTarget, {
        source_name: sourceName,
        document_format: "json",
        document,
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["synthetic-assets", selectedTarget] }),
  });
  const canWrite = user?.role === "admin" || user?.role === "analyst";
  const canImport = canWrite && sourceName.trim().length > 0 && isJsonObject(document);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-text-primary">{title}</h1>
          <p className="text-xs text-text-secondary">Import a local synthetic asset fixture; no discovery traffic is performed.</p>
        </div>
        <Badge tone="warning">Synthetic only</Badge>
      </div>
      {targets.isLoading && <LoadingSpinner label="Loading targets..." />}
      {targets.isError && <ErrorState title="Targets unavailable" message={targets.error.message} onRetry={() => targets.refetch()} />}
      {targets.isSuccess && targets.data.items.length === 0 && (
        <EmptyState title="No targets" description="Create an authorized target before attaching synthetic inventory." />
      )}
      {targets.isSuccess && targets.data.items.length > 0 && (
        <>
          <Card>
            <CardHeader><CardTitle>Fixture Import</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              <FormField id="asset-target" label="Target">
                <Select id="asset-target" value={selectedTarget} onChange={(event) => setTargetId(event.target.value)}>
                  {targets.data.items.map((target) => <option key={target.id} value={target.id}>{target.name}</option>)}
                </Select>
              </FormField>
              {canWrite ? (
                <div className="grid gap-3 lg:grid-cols-2">
                  <FormField id="fixture-source" label="Source label">
                    <Input id="fixture-source" value={sourceName} onChange={(event) => setSourceName(event.target.value)} mono required />
                  </FormField>
                  <FormField id="fixture-document" label="Local JSON document" error={document.trim() && !isJsonObject(document) ? "Enter a valid JSON object." : undefined}>
                    <textarea
                      id="fixture-document"
                      className="min-h-28 w-full rounded-md border border-border bg-surface px-3 py-2 font-mono text-xs text-text-primary"
                      value={document}
                      onChange={(event) => setDocument(event.target.value)}
                      aria-invalid={Boolean(document.trim() && !isJsonObject(document))}
                    />
                  </FormField>
                </div>
              ) : <PermissionDenied message="Your role can view inventory but cannot import fixtures." />}
              {canWrite && (
                <Button disabled={!canImport} loading={mutation.isPending} onClick={() => mutation.mutate()}>
                  Import synthetic assets
                </Button>
              )}
              {mutation.isError && <ErrorState title="Import failed" message={mutation.error.message} />}
              {mutation.isSuccess && <p role="status" className="text-xs text-status-success">Imported {mutation.data.created_count} asset records.</p>}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Discovered Assets</CardTitle></CardHeader>
            <CardContent>
              {assets.isLoading && <LoadingSpinner label="Loading synthetic assets..." />}
              {assets.isError && <ErrorState title="Assets unavailable" message={assets.error.message} onRetry={() => assets.refetch()} />}
              {assets.isSuccess && assets.data.items.length === 0 && <EmptyState title="No synthetic assets" description="Import a fixture document to populate this inventory." />}
              {assets.isSuccess && assets.data.items.length > 0 && (
                <div className="grid gap-3 md:grid-cols-2">
                  {assets.data.items.map((asset) => (
                    <div key={asset.id} className="rounded-lg border border-border bg-surface p-3">
                      <div className="flex items-center justify-between gap-2">
                        <p className="font-medium text-text-primary">{asset.name}</p>
                        <Badge>{asset.asset_kind}</Badge>
                      </div>
                      <p className="mt-1 text-xs text-text-secondary">{asset.description || "No description"}</p>
                      <p className="mt-2 break-all font-mono text-[11px] text-text-muted">{asset.source_record_id}</p>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}

export function ReconnaissancePage() {
  return <SyntheticAssetInventoryPage title="Reconnaissance" />;
}

export function AssetsPage() {
  return <SyntheticAssetInventoryPage title="Assets & Endpoints" />;
}

export function WebAssessmentPage() {
  const profiles = useQuery({ queryKey: ["synthetic-profiles"], queryFn: () => apiClient.listSyntheticProfiles() });
  const compatibleProfiles = profiles.data?.profiles.filter((profile) => profile.compatible_assessment_types.includes("web") || profile.compatible_assessment_types.includes("hybrid")) ?? [];
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="text-lg font-semibold text-text-primary">Web Assessment</h1><p className="text-xs text-text-secondary">Choose a web-compatible synthetic profile in the assessment workbench.</p></div>
        <Link className="text-xs font-medium text-brand hover:underline" to="/assessments">Open assessment workbench</Link>
      </div>
      {profiles.isLoading && <LoadingSpinner label="Loading synthetic profiles..." />}
      {profiles.isError && <ErrorState title="Profiles unavailable" message={profiles.error.message} onRetry={() => profiles.refetch()} />}
      {profiles.isSuccess && compatibleProfiles.length === 0 && <EmptyState title="No web profiles available" description="The profile catalog has no profiles compatible with web or hybrid assessments." />}
      {profiles.isSuccess && compatibleProfiles.length > 0 && (
        <div className="grid gap-3 md:grid-cols-2">
          {compatibleProfiles.map((profile) => (
            <Card key={profile.profile_id}>
              <CardHeader><CardTitle>{profile.name}</CardTitle><Badge tone="info">Fixture only</Badge></CardHeader>
              <CardContent className="space-y-2 text-xs text-text-secondary">
                <p>{profile.description}</p>
                <p>{profile.fixtures.length} synthetic fixture records</p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

export function ApiAssessmentPage() {
  const [assetId, setAssetId] = useState("");
  const [sourceName, setSourceName] = useState("lab-openapi");
  const [document, setDocument] = useState('{"openapi":"3.0.3","info":{"title":"Synthetic API","version":"1.0"},"paths":{"/items":{"get":{"operationId":"listItems","summary":"List fixture items","responses":{"200":{"description":"Synthetic response"}}}}}}');
  const [assessmentFixtureDocument, setAssessmentFixtureDocument] = useState(
    '{"response_headers":["content-type"],"cors":{"allow_origins":["*"],"allow_credentials":false},"tls":{"https_enforced":false,"minimum_version":"TLS1.2"},"rate_limiting":{"configured":false},"error_responses":[{"status_code":500,"body":"Internal server error"}]}',
  );
  const [assessmentId, setAssessmentId] = useState("");
  const [protocolSourceName, setProtocolSourceName] = useState("lab-protocols");
  const [protocolDocument, setProtocolDocument] = useState(JSON.stringify({
    schema_version: 1,
    graphql_schema: "type Query { status: String! items(limit: Int): [Item!]! } type Item { id: ID! name: String! }",
    websocket_endpoints: [
      { path: "/ws/events", transport: "wss", authentication: "required", origin_policy: "same_origin", subprotocols: ["events.v1"] },
    ],
  }, null, 2));
  const targets = useTargets();
  const [targetId, setTargetId] = useState("");
  const selectedTarget = targetId || targets.data?.items[0]?.id || "";
  const assets = useQuery({
    queryKey: ["synthetic-assets", selectedTarget],
    queryFn: () => apiClient.listAssets(selectedTarget),
    enabled: Boolean(selectedTarget),
  });
  const operations = useQuery({
    queryKey: ["api-operations", selectedTarget, assetId],
    queryFn: () => apiClient.listAssetApiOperations(selectedTarget, assetId),
    enabled: Boolean(selectedTarget && assetId),
  });
  const protocolInventory = useQuery({
    queryKey: ["protocol-inventory", selectedTarget, assetId],
    queryFn: () => apiClient.listProtocolInventory(selectedTarget, assetId),
    enabled: Boolean(selectedTarget && assetId),
  });
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: () => apiClient.importOpenApiFixture(assetId, { source_name: sourceName, document_format: "json", document }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["api-operations", selectedTarget, assetId] });
    },
  });
  const restAssessmentMutation = useMutation({
    mutationFn: () =>
      apiClient.runRestFixtureAssessment({
        document_format: "json",
        openapi_document: document,
        fixture: JSON.parse(assessmentFixtureDocument),
        assessment_id: assessmentId || null,
      }),
  });
  const protocolMutation = useMutation({
    mutationFn: () => apiClient.importProtocolFixture(assetId, {
      source_name: protocolSourceName,
      document_format: "json",
      document: protocolDocument,
    }),
    onSuccess: () => queryClient.invalidateQueries({
      queryKey: ["protocol-inventory", selectedTarget, assetId],
    }),
  });
  const canWrite = user?.role === "admin" || user?.role === "analyst";
  const canImport = canWrite && sourceName.trim().length > 0 && isJsonObject(document);

  return (
    <div className="space-y-5">
      <div><h1 className="text-lg font-semibold text-text-primary">API Assessment</h1><p className="text-xs text-text-secondary">Import bounded OpenAPI fixtures and review operation metadata only.</p></div>
      {targets.isLoading && <LoadingSpinner label="Loading targets..." />}
      {targets.isError && <ErrorState title="Targets unavailable" message={targets.error.message} onRetry={() => targets.refetch()} />}
      {targets.isSuccess && targets.data.items.length === 0 && <EmptyState title="No targets" description="Create an authorized target before importing OpenAPI fixtures." />}
      {targets.isSuccess && targets.data.items.length > 0 && (
        <>
          <Card>
            <CardHeader><CardTitle>Local OpenAPI Import</CardTitle></CardHeader>
            <CardContent className="space-y-3">
              <div className="grid gap-3 md:grid-cols-2">
                <FormField id="api-target" label="Target">
                  <Select id="api-target" value={selectedTarget} onChange={(event) => { setTargetId(event.target.value); setAssetId(""); }}>
                    {targets.data.items.map((target) => <option key={target.id} value={target.id}>{target.name}</option>)}
                  </Select>
                </FormField>
                <FormField id="api-asset" label="Synthetic asset">
                  <Select id="api-asset" value={assetId} onChange={(event) => setAssetId(event.target.value)} disabled={assets.isLoading || assets.isError || assets.data?.items.length === 0}>
                    <option value="">Select an asset</option>
                    {assets.data?.items
                      .filter((asset) => asset.asset_kind === "api")
                      .map((asset) => <option key={asset.id} value={asset.id}>{asset.name}</option>)}
                  </Select>
                </FormField>
              </div>
              {assets.isLoading && <LoadingSpinner label="Loading assets..." />}
              {assets.isError && <ErrorState title="Assets unavailable" message={assets.error.message} onRetry={() => assets.refetch()} />}
              {assets.isSuccess && assets.data.items.length === 0 && <EmptyState title="No synthetic assets" description="Import an asset fixture before adding API operations." />}
              {canWrite && assetId ? (
                <>
                  <FormField id="openapi-source" label="Source label"><Input id="openapi-source" mono value={sourceName} onChange={(event) => setSourceName(event.target.value)} required /></FormField>
                  <FormField id="openapi-document" label="OpenAPI JSON document" error={document.trim() && !isJsonObject(document) ? "Enter a valid JSON object." : undefined}>
                    <textarea id="openapi-document" aria-label="OpenAPI JSON document" aria-invalid={Boolean(document.trim() && !isJsonObject(document))} className="min-h-36 w-full rounded-md border border-border bg-surface px-3 py-2 font-mono text-xs text-text-primary" value={document} onChange={(event) => setDocument(event.target.value)} />
                  </FormField>
                  <Button disabled={!canImport} loading={mutation.isPending} onClick={() => mutation.mutate()}>Import local OpenAPI fixture</Button>
                </>
              ) : assetId ? <PermissionDenied message="Your role cannot import OpenAPI fixtures." /> : null}
              {mutation.isError && <ErrorState title="Import failed" message={mutation.error.message} />}
              {mutation.isSuccess && <p role="status" className="text-xs text-status-success">Imported {mutation.data.created_count} operation records.</p>}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Deterministic REST Configuration Assessment</CardTitle>
              <Badge tone="warning">Fixture only</Badge>
            </CardHeader>
            <CardContent className="space-y-3">
              <p className="text-xs text-text-secondary">
                Analyzes the OpenAPI document and supplied response/CORS/TLS/rate-limit fixtures.
                It makes no live HTTP requests and findings remain unverified.
              </p>
              <FormField id="rest-fixture" label="Response and configuration fixture JSON">
                <textarea
                  id="rest-fixture"
                  aria-label="REST configuration fixture"
                  className="min-h-28 w-full rounded-md border border-border bg-surface px-3 py-2 font-mono text-xs text-text-primary"
                  value={assessmentFixtureDocument}
                  onChange={(event) => setAssessmentFixtureDocument(event.target.value)}
                />
              </FormField>
              <FormField id="rest-assessment-id" label="Assessment ID (optional; persists findings)">
                <Input
                  id="rest-assessment-id"
                  mono
                  value={assessmentId}
                  onChange={(event) => setAssessmentId(event.target.value)}
                  placeholder="Leave blank for response-only analysis"
                />
              </FormField>
              <Button
                disabled={!canWrite || !isJsonObject(document) || !isJsonObject(assessmentFixtureDocument)}
                loading={restAssessmentMutation.isPending}
                onClick={() => restAssessmentMutation.mutate()}
              >
                Run static REST assessment
              </Button>
              {restAssessmentMutation.isError && (
                <ErrorState
                  title="Assessment failed"
                  message={restAssessmentMutation.error instanceof Error ? restAssessmentMutation.error.message : "Unable to assess fixture."}
                />
              )}
              {restAssessmentMutation.isSuccess && (
                <div className="space-y-2">
                  <p role="status" className="text-xs text-status-success">
                    {restAssessmentMutation.data.findings.length} finding(s) across {restAssessmentMutation.data.operation_count} operation(s). No live requests made.
                  </p>
                  {restAssessmentMutation.data.persisted_finding_ids.length > 0 && (
                    <p className="text-xs text-status-success">
                      Persisted {restAssessmentMutation.data.persisted_finding_ids.length} finding(s) in the selected assessment.
                    </p>
                  )}
                  {restAssessmentMutation.data.findings.map((finding) => (
                    <div key={finding.finding_id} className="rounded border border-border p-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium text-text-primary">{finding.title}</span>
                        <Badge tone={finding.severity === "medium" ? "warning" : "neutral"}>
                          {finding.severity} / {finding.cvss_score}
                        </Badge>
                      </div>
                      <p className="mt-1 text-text-secondary">Evidence: {finding.component} — {finding.basis}</p>
                      <p className="mt-1 font-mono text-text-muted">{finding.cvss_vector}</p>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Operation Inventory</CardTitle></CardHeader>
            <CardContent>
              {!assetId && <EmptyState title="Select an asset" description="Choose a synthetic asset to view its local operation inventory." />}
              {operations.isLoading && <LoadingSpinner label="Loading operations..." />}
              {operations.isError && <ErrorState title="Operations unavailable" message={operations.error.message} onRetry={() => operations.refetch()} />}
              {operations.isSuccess && operations.data.items.length === 0 && <EmptyState title="No operations" description="Import an OpenAPI fixture to inventory operations." />}
              {operations.isSuccess && operations.data.items.map((operation) => (
                <div key={operation.id} className="border-b border-border py-3 text-xs last:border-0">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span><Badge>{operation.method}</Badge> <code>{operation.path}</code></span>
                    <span className="text-text-secondary">{operation.summary || operation.operation_id || "No summary"}</span>
                  </div>
                  <details className="mt-2 text-text-secondary">
                    <summary className="cursor-pointer">Parameters, schemas & metadata</summary>
                    <div className="mt-2 space-y-2">
                      <p>
                        Parameters: {operation.parameters.length === 0
                          ? "none"
                          : operation.parameters.map((parameter) =>
                            `${parameter.name} (${parameter.location}${parameter.required ? ", required" : ""}${parameter.schema_type ? `, ${parameter.schema_type}` : ""})`,
                          ).join(", ")}
                      </p>
                      <p>
                        Authentication metadata: {operation.auth_required
                          ? `required (${operation.security_schemes.map((scheme) => scheme.type).join(", ") || "scheme reference"})`
                          : operation.security_declared ? "explicitly not required" : "not declared"}
                      </p>
                      <p>Documented auth responses: {operation.documented_auth_responses.join(", ") || "none"}</p>
                      <pre className="max-h-48 overflow-auto rounded-md border border-border bg-surface p-2 text-[11px]">
                        {JSON.stringify({
                          request_schemas: operation.request_schemas,
                          response_schemas: operation.response_schemas,
                          parameter_schemas: operation.parameters.map(({ name, schema }) => ({ name, schema })).filter((parameter) => parameter.schema),
                        }, null, 2)}
                      </pre>
                      <p className="text-text-muted">Specification metadata only; no endpoint or credentials are replayed.</p>
                    </div>
                  </details>
                </div>
              ))}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>GraphQL & WebSocket Fixture Inventory</CardTitle><Badge tone="warning">Local only</Badge></CardHeader>
            <CardContent className="space-y-4">
              <p className="text-xs text-text-secondary">
                Parse local GraphQL SDL and declared WebSocket route metadata. Validation is bounded and static; no endpoint is contacted.
              </p>
              {canWrite && assetId ? (
                <>
                  <FormField id="protocol-source" label="Source label">
                    <Input id="protocol-source" mono value={protocolSourceName} onChange={(event) => setProtocolSourceName(event.target.value)} />
                  </FormField>
                  <FormField id="protocol-document" label="Local JSON fixture">
                    <textarea
                      id="protocol-document"
                      aria-label="GraphQL and WebSocket JSON fixture"
                      className="min-h-36 w-full rounded-md border border-border bg-surface px-3 py-2 font-mono text-xs text-text-primary"
                      value={protocolDocument}
                      onChange={(event) => setProtocolDocument(event.target.value)}
                    />
                  </FormField>
                  <Button loading={protocolMutation.isPending} onClick={() => protocolMutation.mutate()}>
                    Import and validate local fixture
                  </Button>
                </>
              ) : assetId ? <PermissionDenied message="Your role cannot import protocol fixtures." /> : null}
              {protocolMutation.isError && <ErrorState title="Protocol fixture rejected" message={protocolMutation.error.message} />}
              {protocolMutation.isSuccess && (
                <p role="status" className="text-xs text-status-success">
                  Inventoried {protocolMutation.data.graphql_type_count} GraphQL types, {protocolMutation.data.websocket_endpoint_count} WebSocket endpoints, and recorded {protocolMutation.data.validation_findings.length} static review notes.
                </p>
              )}
              {protocolInventory.isLoading && <LoadingSpinner label="Loading protocol inventory..." />}
              {protocolInventory.isError && <ErrorState title="Protocol inventory unavailable" message={protocolInventory.error.message} onRetry={() => protocolInventory.refetch()} />}
              {protocolInventory.isSuccess && protocolInventory.data.items.length === 0 && (
                <EmptyState title="No protocol fixtures" description="Import a local fixture to inventory GraphQL types and WebSocket routes." />
              )}
              {protocolInventory.isSuccess && protocolInventory.data.items.map((batch) => (
                <div key={batch.id} className="space-y-3 rounded-md border border-border p-3">
                  <p className="text-xs text-text-secondary">
                    {batch.source_name}: {batch.graphql_type_count} types / {batch.graphql_field_count} fields, {batch.websocket_endpoint_count} WebSocket endpoints
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {batch.graphql_types.map((type) => (
                      <div key={type.name} className="rounded border border-border px-2 py-1 text-xs">
                        <Badge>{type.name} · {type.kind}</Badge>
                        {type.fields.length > 0 && (
                          <ul className="mt-1 space-y-0.5 font-mono text-[11px] text-text-secondary">
                            {type.fields.map((field) => (
                              <li key={`${field.name}-${field.type}`}>
                                {field.name}
                                {field.arguments.length > 0 && (
                                  <>({field.arguments.map((argument) => `${argument.name}: ${argument.type}`).join(", ")})</>
                                )}
                                : {field.type}
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    ))}
                  </div>
                  {batch.websocket_endpoints.map((endpoint) => (
                    <p key={endpoint.path} className="font-mono text-xs text-text-primary">
                      {endpoint.transport.toUpperCase()} {endpoint.path} · auth {endpoint.authentication} · origin {endpoint.origin_policy}
                    </p>
                  ))}
                  {batch.validation_findings.map((finding) => (
                    <div key={`${finding.rule_id}-${finding.evidence.path}`} className="rounded border border-border p-2 text-xs">
                      <div className="flex items-center gap-2"><Badge tone={finding.severity === "warning" ? "warning" : "info"}>{finding.severity}</Badge><span className="font-medium text-text-primary">{finding.title}</span></div>
                      <p className="mt-1 text-text-secondary">{finding.description}</p>
                      <p className="mt-1 font-mono text-text-muted">{finding.evidence.path}</p>
                    </div>
                  ))}
                  {batch.validation_findings.length === 0 && (
                    <p className="text-xs text-text-secondary">No static review notes for this fixture.</p>
                  )}
                </div>
              ))}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
