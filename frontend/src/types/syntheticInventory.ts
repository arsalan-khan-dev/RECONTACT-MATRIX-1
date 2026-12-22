export type InventoryDocumentFormat = "json" | "yaml";
export type InventoryOrigin = "synthetic_fixture";
export type InventoryAssetKind = "web_application" | "api" | "service" | "other";
export type ApiOperationMethod =
  | "get"
  | "post"
  | "put"
  | "patch"
  | "delete"
  | "options"
  | "head";

export interface AssetFixtureRecord {
  source_record_id: string;
  name: string;
  asset_kind: InventoryAssetKind;
  description?: string | null;
}

export interface AssetFixtureDocument {
  schema_version: 1;
  assets: AssetFixtureRecord[];
}

export interface AssetFixtureImportPayload {
  source_name: string;
  document_format: InventoryDocumentFormat;
  document: string;
}

export interface OpenApiFixtureImportPayload {
  source_name: string;
  document_format: InventoryDocumentFormat;
  document: string;
}

export interface AssetImportBatchRead {
  id: string;
  target_id: string;
  source_name: string;
  document_format: InventoryDocumentFormat;
  origin: InventoryOrigin;
  document_sha256: string;
  total_records: number;
  created_count: number;
  linked_count: number;
  submitted_by: string;
  created_at: string;
  updated_at: string;
}

export interface DiscoveredAssetRead {
  id: string;
  target_id: string;
  import_batch_id: string;
  source_name: string;
  source_record_id: string;
  origin: InventoryOrigin;
  fingerprint: string;
  name: string;
  asset_kind: InventoryAssetKind;
  description: string | null;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface PaginatedAssetsRead {
  items: DiscoveredAssetRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface OpenApiImportBatchRead {
  id: string;
  asset_id: string;
  source_name: string;
  document_format: InventoryDocumentFormat;
  origin: InventoryOrigin;
  spec_version: string;
  title: string;
  document_sha256: string;
  total_operations: number;
  created_count: number;
  linked_count: number;
  submitted_by: string;
  created_at: string;
  updated_at: string;
}

export interface ApiOperationParameterRead {
  name: string;
  location: "path" | "query" | "header" | "cookie";
  required: boolean;
  schema_type: string | null;
  schema: Record<string, unknown> | null;
}

export interface ApiOperationRead {
  id: string;
  asset_id: string;
  import_batch_id: string;
  method: ApiOperationMethod;
  path: string;
  operation_id: string | null;
  summary: string | null;
  deprecated: boolean;
  parameters: ApiOperationParameterRead[];
  request_schemas: Array<Record<string, unknown>>;
  response_schemas: Array<Record<string, unknown>>;
  security_declared: boolean;
  auth_required: boolean;
  security_requirements: string[][];
  security_schemes: Array<{ name: string; type: string }>;
  documented_auth_responses: string[];
  fingerprint: string;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface PaginatedApiOperationsRead {
  items: ApiOperationRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface ProtocolFixtureImportPayload {
  source_name: string;
  document_format: InventoryDocumentFormat;
  document: string;
}

export interface GraphqlTypeRead {
  name: string;
  kind: string;
  fields: Array<{
    name: string;
    type: string;
    arguments: Array<{ name: string; type: string }>;
  }>;
}

export interface ProtocolValidationFindingRead {
  rule_id: string;
  severity: "info" | "warning";
  title: string;
  description: string;
  evidence: Record<string, string>;
}

export interface ProtocolInventoryImportRead {
  id: string;
  asset_id: string;
  source_name: string;
  document_format: InventoryDocumentFormat;
  origin: InventoryOrigin;
  document_sha256: string;
  graphql_type_count: number;
  graphql_field_count: number;
  websocket_endpoint_count: number;
  graphql_types: GraphqlTypeRead[];
  websocket_endpoints: Array<{
    path: string;
    transport: "ws" | "wss";
    authentication: "required" | "not_declared";
    origin_policy: "allowlist" | "same_origin" | "wildcard" | "not_declared";
    subprotocols: string[];
  }>;
  validation_findings: ProtocolValidationFindingRead[];
  submitted_by: string;
  created_at: string;
}

export interface PaginatedProtocolInventoryRead {
  items: ProtocolInventoryImportRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface RestAssessmentFixturePayload {
  response_headers?: string[] | null;
  cors?: {
    allow_origins: Array<"*" | "same_origin" | "fixture_origin">;
    allow_credentials?: boolean | null;
  } | null;
  tls?: {
    https_enforced?: boolean | null;
    minimum_version?: "TLS1.0" | "TLS1.1" | "TLS1.2" | "TLS1.3" | "unknown" | null;
  } | null;
  rate_limiting?: { configured: boolean } | null;
  error_responses?: Array<{ status_code: number; body: string }>;
}

export interface RestAssessmentFindingRead {
  finding_id: string;
  rule_id: string;
  title: string;
  severity: "info" | "low" | "medium";
  cvss_vector: string;
  cvss_score: number;
  cvss_severity: "none" | "low" | "medium";
  component: string;
  verification_status: "unverified";
  basis: "inferred" | "fixture_observation";
  evidence: Record<string, string | number | boolean | string[]>;
}

export interface RestAssessmentRead {
  assessment_mode: "static_fixture_only";
  live_requests_made: false;
  operation_count: number;
  findings: RestAssessmentFindingRead[];
  persisted_finding_ids: string[];
}
