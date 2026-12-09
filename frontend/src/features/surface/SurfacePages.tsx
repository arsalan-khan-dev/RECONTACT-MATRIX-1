import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { FormField, Input } from "../../components/ui/FormField";
import { PermissionDenied } from "../../components/ui/PermissionDenied";
import { Select } from "../../components/ui/Select";
import { EmptyState, ErrorState, LoadingSpinner } from "../../components/ui/States";
import { apiClient } from "../../lib/apiClient";
import { useAuth } from "../auth/AuthContext";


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

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-text-primary">{title}</h1>
          <p className="text-xs text-text-secondary">Import a local synthetic asset fixture; no discovery traffic is performed.</p>
        </div>
        <Badge tone="warning">Synthetic only</Badge>
      </div>
      {targets.isError && <ErrorState title="Targets unavailable" message={targets.error.message} onRetry={() => targets.refetch()} />}
      {targets.isSuccess && targets.data.items.length === 0 && (
        <EmptyState title="No targets" description="Create an authorized target before attaching synthetic inventory." />
      )}
      {targets.isSuccess && targets.data.items.length > 0 && (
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
                  <Input id="fixture-source" value={sourceName} onChange={(event) => setSourceName(event.target.value)} mono />
                </FormField>
                <FormField id="fixture-document" label="Local JSON document">
                  <textarea
                    id="fixture-document"
                    className="min-h-28 w-full rounded-md border border-border bg-surface px-3 py-2 font-mono text-xs text-text-primary"
                    value={document}
                    onChange={(event) => setDocument(event.target.value)}
                  />
                </FormField>
              </div>
            ) : <PermissionDenied message="Your role can view inventory but cannot import fixtures." />}
            {canWrite && (
              <Button loading={mutation.isPending} onClick={() => mutation.mutate()}>
                Import synthetic assets
              </Button>
            )}
            {mutation.isError && <ErrorState title="Import failed" message={mutation.error.message} />}
            {mutation.isSuccess && <p role="status" className="text-xs text-status-success">Imported {mutation.data.created_count} asset records.</p>}
          </CardContent>
        </Card>
      )}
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
  return (
    <div className="space-y-5">
      <div><h1 className="text-lg font-semibold text-text-primary">Web Assessment</h1><p className="text-xs text-text-secondary">Select a web-compatible fixture profile from an assessment workbench.</p></div>
      {profiles.isLoading && <LoadingSpinner label="Loading synthetic profiles..." />}
      {profiles.isError && <ErrorState title="Profiles unavailable" message={profiles.error.message} onRetry={() => profiles.refetch()} />}
      {profiles.isSuccess && (
        <div className="grid gap-3 md:grid-cols-2">
          {profiles.data.profiles.filter((profile) => profile.compatible_assessment_types.includes("web") || profile.compatible_assessment_types.includes("hybrid")).map((profile) => (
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
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: () => apiClient.importOpenApiFixture(assetId, { source_name: sourceName, document_format: "json", document }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["api-operations", selectedTarget, assetId] });
    },
  });
  const canWrite = user?.role === "admin" || user?.role === "analyst";

  return (
    <div className="space-y-5">
      <div><h1 className="text-lg font-semibold text-text-primary">API Assessment</h1><p className="text-xs text-text-secondary">Import bounded OpenAPI fixtures and review operation metadata only.</p></div>
      {targets.isError && <ErrorState title="Targets unavailable" message={targets.error.message} onRetry={() => targets.refetch()} />}
      {targets.isSuccess && (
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
                  <Select id="api-asset" value={assetId} onChange={(event) => setAssetId(event.target.value)} disabled={assets.isLoading}>
                    <option value="">Select an asset</option>
                    {assets.data?.items.map((asset) => <option key={asset.id} value={asset.id}>{asset.name}</option>)}
                  </Select>
                </FormField>
              </div>
              {canWrite && assetId ? (
                <>
                  <FormField id="openapi-source" label="Source label"><Input id="openapi-source" mono value={sourceName} onChange={(event) => setSourceName(event.target.value)} /></FormField>
                  <textarea id="openapi-document" aria-label="OpenAPI JSON document" className="min-h-36 w-full rounded-md border border-border bg-surface px-3 py-2 font-mono text-xs text-text-primary" value={document} onChange={(event) => setDocument(event.target.value)} />
                  <Button loading={mutation.isPending} onClick={() => mutation.mutate()}>Import local OpenAPI fixture</Button>
                </>
              ) : assetId ? <PermissionDenied message="Your role cannot import OpenAPI fixtures." /> : null}
              {mutation.isError && <ErrorState title="Import failed" message={mutation.error.message} />}
              {mutation.isSuccess && <p role="status" className="text-xs text-status-success">Imported {mutation.data.created_count} operation records.</p>}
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
                <div key={operation.id} className="flex items-center justify-between border-b border-border py-2 text-xs last:border-0">
                  <span><Badge>{operation.method}</Badge> <code>{operation.path}</code></span>
                  <span className="text-text-secondary">{operation.summary || operation.operation_id || "No summary"}</span>
                </div>
              ))}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
