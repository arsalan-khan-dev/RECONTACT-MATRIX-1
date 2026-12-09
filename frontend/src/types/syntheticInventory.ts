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
