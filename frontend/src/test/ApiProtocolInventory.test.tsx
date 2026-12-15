import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiAssessmentPage } from "../features/surface/SurfacePages";
import { apiClient, setStoredToken } from "../lib/apiClient";
import { renderWithAuth } from "./testUtils";

const TARGETS = {
  items: [{
    id: "target-1",
    name: "Synthetic target",
    description: null,
    target_type: "api" as const,
    base_url: "https://fixture.invalid",
    lab_reference: "lab-1",
    authorization_reference: "approval-1",
    authorization_confirmed: true,
    status: "active" as const,
    created_by: "analyst-1",
    updated_by: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
  }],
  total: 1,
  limit: 100,
  offset: 0,
};

const ASSETS = {
  items: [{
    id: "asset-1",
    target_id: "target-1",
    import_batch_id: "asset-batch-1",
    source_name: "fixture",
    source_record_id: "api-1",
    origin: "synthetic_fixture" as const,
    fingerprint: "a".repeat(64),
    name: "Synthetic API",
    asset_kind: "api" as const,
    description: null,
    created_by: "analyst-1",
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
  }],
  total: 1,
  limit: 50,
  offset: 0,
};

const PROTOCOL_IMPORT = {
  id: "protocol-batch-1",
  asset_id: "asset-1",
  source_name: "lab-protocols",
  document_format: "json" as const,
  origin: "synthetic_fixture" as const,
  document_sha256: "b".repeat(64),
  graphql_type_count: 1,
  graphql_field_count: 1,
  websocket_endpoint_count: 1,
  graphql_types: [{
    name: "Query",
    kind: "object",
    fields: [{ name: "status", type: "String!", arguments: [] }],
  }],
  websocket_endpoints: [{
    path: "/ws/events",
    transport: "wss" as const,
    authentication: "required" as const,
    origin_policy: "same_origin" as const,
    subprotocols: ["events.v1"],
  }],
  validation_findings: [],
  submitted_by: "analyst-1",
  created_at: "2026-12-10T10:00:00Z",
};

describe("API protocol inventory", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
  });

  it("imports a local GraphQL/WebSocket fixture and displays persisted metadata", async () => {
    vi.spyOn(apiClient, "listTargets").mockResolvedValue(TARGETS);
    vi.spyOn(apiClient, "listAssets").mockResolvedValue(ASSETS);
    vi.spyOn(apiClient, "listAssetApiOperations").mockResolvedValue({
      items: [],
      total: 0,
      limit: 50,
      offset: 0,
    });
    vi.spyOn(apiClient, "listProtocolInventory")
      .mockResolvedValueOnce({
        items: [],
        total: 0,
        limit: 20,
        offset: 0,
      })
      .mockResolvedValue({
      items: [PROTOCOL_IMPORT],
      total: 1,
      limit: 20,
      offset: 0,
      });
    const importFixture = vi.spyOn(apiClient, "importProtocolFixture").mockResolvedValue(PROTOCOL_IMPORT);

    await renderWithAuth(<ApiAssessmentPage />, {
      role: "analyst",
      routePath: "/api-assessment",
      initialEntries: ["/api-assessment"],
    });
    const user = userEvent.setup();
    await screen.findByRole("option", { name: "Synthetic API" }, { timeout: 5000 });
    await user.selectOptions(await screen.findByLabelText("Synthetic asset"), "asset-1");

    expect(await screen.findByText("GraphQL & WebSocket Fixture Inventory")).toBeInTheDocument();
    expect(screen.getByText("No protocol fixtures")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Import and validate local fixture" }));

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Inventoried 1 GraphQL types, 1 WebSocket endpoints",
    );
    expect(importFixture).toHaveBeenCalledWith(
      "asset-1",
      expect.objectContaining({
        source_name: "lab-protocols",
        document_format: "json",
        document: expect.stringContaining("/ws/events"),
      }),
    );
    expect(await screen.findByText(/WSS \/ws\/events/)).toBeInTheDocument();
    expect(screen.getByText("status: String!")).toBeInTheDocument();
  });
});
