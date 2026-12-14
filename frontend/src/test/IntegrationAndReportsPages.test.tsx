import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiAssessmentPage, AssetsPage } from "../features/surface/SurfacePages";
import { ReportsPage } from "../features/reports/ReportsPages";
import { apiClient, setStoredToken } from "../lib/apiClient";
import type { TargetRead } from "../types/governance";
import type { AssetImportBatchRead, DiscoveredAssetRead, PaginatedAssetsRead } from "../types/syntheticInventory";
import type { ReportRead } from "../types/phase5";
import { renderWithAuth } from "./testUtils";

const target: TargetRead = {
  id: "target-1",
  name: "Fixture lab",
  description: "Synthetic-only lab",
  target_type: "web",
  base_url: "http://fixture.local",
  lab_reference: "fixture-lab",
  authorization_reference: "AUTH-1",
  authorization_confirmed: true,
  status: "active",
  created_by: "user-analyst-1",
  updated_by: null,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

const asset: DiscoveredAssetRead = {
  id: "asset-1",
  target_id: target.id,
  import_batch_id: "batch-1",
  source_name: "lab-fixture",
  source_record_id: "web-1",
  origin: "synthetic_fixture",
  fingerprint: "asset-fingerprint",
  name: "Synthetic web application",
  asset_kind: "api",
  description: null,
  created_by: "user-analyst-1",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

const assetImport: AssetImportBatchRead = {
  id: "batch-1",
  target_id: target.id,
  source_name: "lab-fixture",
  document_format: "json",
  origin: "synthetic_fixture",
  document_sha256: "hash",
  total_records: 1,
  created_count: 1,
  linked_count: 0,
  submitted_by: "user-analyst-1",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

const report: ReportRead = {
  id: "report-1",
  assessment_id: "assessment-1",
  snapshot_id: "snapshot-1",
  report_type: "full",
  format: "pdf",
  template_version: "1",
  status: "completed",
  canonical_payload_hash: "hash",
  created_by: "user-analyst-1",
  created_at: "2026-12-01T10:00:00Z",
  completed_at: "2026-12-01T10:00:00Z",
  expires_at: null,
};

function emptyAssets(): PaginatedAssetsRead {
  return { items: [], total: 0, limit: 100, offset: 0 };
}

describe("integration and reporting workflows", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
  });

  it("imports a local asset fixture and refreshes the inventory", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "listTargets").mockResolvedValue({
      items: [target],
      total: 1,
      limit: 100,
      offset: 0,
    });
    vi.spyOn(apiClient, "listAssets")
      .mockResolvedValueOnce(emptyAssets())
      .mockResolvedValue({ items: [asset], total: 1, limit: 100, offset: 0 });
    const importFixture = vi.spyOn(apiClient, "importAssetFixture").mockResolvedValue(assetImport);

    await renderWithAuth(<AssetsPage />, { role: "analyst", routePath: "/assets", initialEntries: ["/assets"] });

    const documentField = screen.getByLabelText("Local JSON document");
    await user.clear(documentField);
    await user.type(documentField, "not json");
    expect(screen.getByRole("button", { name: "Import synthetic assets" })).toBeDisabled();
    expect(screen.getByText("Enter a valid JSON object.")).toBeInTheDocument();

    fireEvent.change(documentField, {
      target: { value: '{"schema_version":1,"assets":[{"source_record_id":"web-1","name":"Synthetic Web App","asset_kind":"web_application"}]}' },
    });
    await user.click(screen.getByRole("button", { name: "Import synthetic assets" }));

    expect(await screen.findByText("Imported 1 asset records.")).toBeInTheDocument();
    expect(await screen.findByText("Synthetic web application")).toBeInTheDocument();
    expect(importFixture).toHaveBeenCalledWith(target.id, expect.objectContaining({
      source_name: "lab-fixture",
      document_format: "json",
      document: expect.stringContaining('"source_record_id":"web-1"'),
    }));
  });

  it("imports an OpenAPI fixture and shows refreshed operation metadata", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "listTargets").mockResolvedValue({
      items: [target],
      total: 1,
      limit: 100,
      offset: 0,
    });
    vi.spyOn(apiClient, "listAssets").mockResolvedValue({ items: [asset], total: 1, limit: 100, offset: 0 });
    const operation = {
      id: "operation-1",
      asset_id: asset.id,
      import_batch_id: "openapi-batch-1",
      method: "get" as const,
      path: "/items",
      operation_id: "listItems",
      summary: "List fixture items",
      deprecated: false,
      parameters: [],
      request_schemas: [],
      response_schemas: [],
      security_declared: false,
      auth_required: false,
      security_requirements: [],
      security_schemes: [],
      documented_auth_responses: [],
      fingerprint: "operation-fingerprint",
      created_by: "user-analyst-1",
      created_at: "2026-12-01T10:00:00Z",
      updated_at: "2026-12-01T10:00:00Z",
    };
    vi.spyOn(apiClient, "listAssetApiOperations")
      .mockResolvedValueOnce({ items: [], total: 0, limit: 100, offset: 0 })
      .mockResolvedValue({ items: [operation], total: 1, limit: 100, offset: 0 });
    const importOpenApi = vi.spyOn(apiClient, "importOpenApiFixture").mockResolvedValue({
      id: "openapi-batch-1",
      asset_id: asset.id,
      source_name: "lab-openapi",
      document_format: "json",
      origin: "synthetic_fixture",
      spec_version: "3.0.3",
      title: "Synthetic API",
      document_sha256: "hash",
      total_operations: 1,
      created_count: 1,
      linked_count: 0,
      submitted_by: "user-analyst-1",
      created_at: "2026-12-01T10:00:00Z",
      updated_at: "2026-12-01T10:00:00Z",
    });

    await renderWithAuth(<ApiAssessmentPage />, { role: "analyst", routePath: "/api-assessment", initialEntries: ["/api-assessment"] });
    await user.selectOptions(screen.getByLabelText("Synthetic asset"), asset.id);
    await user.click(screen.getByRole("button", { name: "Import local OpenAPI fixture" }));

    expect(await screen.findByText("Imported 1 operation records.")).toBeInTheDocument();
    expect(await screen.findByText("List fixture items")).toBeInTheDocument();
    expect(importOpenApi).toHaveBeenCalledWith(asset.id, expect.objectContaining({
      source_name: "lab-openapi",
      document_format: "json",
      document: expect.stringContaining('"openapi":"3.0.3"'),
    }));
  });

  it("generates a report from a completed assessment and displays success", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "listReports").mockResolvedValue({ items: [], total: 0, limit: 50, offset: 0 });
    vi.spyOn(apiClient, "listAssessments").mockResolvedValue({
      items: [{
        id: "assessment-1",
        target_id: target.id,
        scope_policy_id: "policy-1",
        name: "Completed lab assessment",
        description: null,
        assessment_type: "web",
        status: "completed",
        notes: null,
        approved_by: null,
        approved_at: null,
        started_at: null,
        completed_at: "2026-12-01T10:00:00Z",
        cancelled_at: null,
        cancellation_reason: null,
        created_by: "user-analyst-1",
        updated_by: null,
        created_at: "2026-12-01T10:00:00Z",
        updated_at: "2026-12-01T10:00:00Z",
      }],
      total: 1,
      limit: 100,
      offset: 0,
    });
    const createReport = vi.spyOn(apiClient, "createAssessmentReport").mockResolvedValue(report);

    await renderWithAuth(<ReportsPage />, { role: "analyst", routePath: "/reports", initialEntries: ["/reports"] });
    await user.selectOptions(await screen.findByLabelText("Completed assessment"), "assessment-1");
    await user.click(screen.getByRole("button", { name: "Generate snapshot-bound report" }));

    expect(await screen.findByText("Report generated successfully.")).toBeInTheDocument();
    expect(createReport).toHaveBeenCalledWith("assessment-1", { report_type: "full", format: "pdf" });
  });
});
