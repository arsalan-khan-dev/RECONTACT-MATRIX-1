# Synthetic Asset and OpenAPI Inventory API

These inventory endpoints accept only caller-supplied JSON/YAML text and persist bounded
synthetic metadata. They do not read server-side file paths, fetch URLs, resolve DNS, crawl,
send HTTP requests, or contact targets. OpenAPI `servers`, examples, request/response bodies,
and remote references are not used to make requests; only local path/method and minimal
parameter metadata are retained. External path-item references are rejected and parameter
references are skipped rather than resolved.

All routes are under `/api/v1`. Authenticated users may read records. `admin` and `analyst`
roles may import. Imports are limited to 256 KiB per document, 100 asset records per asset
fixture, 500 OpenAPI paths, and 2,000 operations. Input is validated as a complete bounded
document before persistence. Raw document text is not stored or included in audit metadata;
the database stores a SHA-256 provenance hash.

## Asset fixture

`POST /targets/{target_id}/asset-imports`

```json
{
  "source_name": "demo-assets",
  "document_format": "json",
  "document": "{\"schema_version\":1,\"assets\":[{\"source_record_id\":\"asset-001\",\"name\":\"Synthetic API\",\"asset_kind\":\"api\",\"description\":\"Local fixture asset.\"}]}"
}
```

`document_format` is `json` or `yaml`. The document root has `schema_version: 1` and an
`assets` array. Records contain only a stable `source_record_id`, a local display `name`,
`asset_kind` (`web_application`, `api`, `service`, or `other`), and optional safe description.
Names and source labels are identifiers, not hostnames, URLs, paths, or network locators.

The response contains the import batch ID and created/linked counts. Repeating an identical
`target_id`, `source_name`, and source record is idempotent. Reusing the record ID with changed
metadata returns `409`.

## OpenAPI fixture

`POST /assets/{asset_id}/openapi-imports`

```json
{
  "source_name": "demo-openapi",
  "document_format": "yaml",
  "document": "openapi: 3.0.3\ninfo:\n  title: Synthetic API\n  version: 1.0.0\npaths:\n  /records/{recordId}:\n    get:\n      operationId: readRecord\n      summary: Read a synthetic record\n"
}
```

The parser supports OpenAPI 3.0/3.1 and Swagger 2.0 route/method metadata. It inventories
`GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS`, and `HEAD` operations. Parameter records
contain only name, location, required flag, and primitive schema type. Schema examples,
security credentials, payloads, and server addresses are not retained. References are never
dereferenced. The target route path is a local metadata template and is never requested.

## Read endpoints

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/targets/{target_id}/assets` | Filter and page through synthetic assets. |
| `GET` | `/targets/{target_id}/assets/{asset_id}` | Retrieve a target-scoped asset. |
| `GET` | `/asset-import-batches/{batch_id}` | Read asset import provenance and counts. |
| `GET` | `/targets/{target_id}/assets/{asset_id}/api-operations` | List the asset's imported operations. |
| `GET` | `/api-operations/{operation_id}` | Read one operation. |
| `GET` | `/openapi-import-batches/{batch_id}` | Read OpenAPI import provenance and counts. |

Asset and operation rows are immutable inventory records in this foundation. Exact repeated
operations link to existing rows; re-importing the same asset/method/path with changed metadata
returns `409` rather than silently replacing previously imported data.
