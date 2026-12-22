import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SecurityIntelligencePage } from "../features/intelligence/SecurityIntelligencePages";
import { apiClient, setStoredToken } from "../lib/apiClient";
import { renderWithAuth } from "./testUtils";

const ASSESSMENTS = {
  items: [{
    id: "assessment-1",
    target_id: "target-1",
    scope_policy_id: "policy-1",
    name: "Fixture assessment",
    description: null,
    assessment_type: "api" as const,
    status: "approved" as const,
    notes: null,
    approved_by: "admin-1",
    approved_at: "2026-12-01T10:00:00Z",
    started_at: null,
    completed_at: null,
    cancelled_at: null,
    cancellation_reason: null,
    created_by: "analyst-1",
    updated_by: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
  }],
  total: 1,
  limit: 100,
  offset: 0,
};

describe("Phase 4 security intelligence page", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
  });

  it("allows analysts to submit bounded structured synthetic records", async () => {
    vi.spyOn(apiClient, "listAssessments").mockResolvedValue(ASSESSMENTS);
    const importSpy = vi.spyOn(apiClient, "createFindingImportBatch").mockResolvedValue({
      id: "batch-1",
      total_records: 1,
      created_count: 1,
      linked_count: 0,
    });

    await renderWithAuth(<SecurityIntelligencePage />, {
      role: "analyst",
      routePath: "/intelligence",
      initialEntries: ["/intelligence"],
    });
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Assessment"), "assessment-1");
    await user.type(screen.getByLabelText("Source name"), "approved-fixtures");
    await user.click(screen.getByRole("button", { name: "Import structured records" }));

    expect(await screen.findByText(/1 findings created, 0 linked/)).toBeInTheDocument();
    expect(importSpy).toHaveBeenCalledWith(expect.objectContaining({
      assessment_id: "assessment-1",
      origin: "synthetic_fixture",
      source_name: "approved-fixtures",
      records: expect.arrayContaining([expect.objectContaining({
        source_record_id: "fixture-001",
        title: "Example finding",
      })]),
    }));
  });

  it("rejects invalid JSON structures without submitting", async () => {
    vi.spyOn(apiClient, "listAssessments").mockResolvedValue(ASSESSMENTS);
    const importSpy = vi.spyOn(apiClient, "createFindingImportBatch");

    await renderWithAuth(<SecurityIntelligencePage />, {
      role: "analyst",
      routePath: "/intelligence",
      initialEntries: ["/intelligence"],
    });
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Assessment"), "assessment-1");
    await user.type(screen.getByLabelText("Source name"), "approved-fixtures");
    fireEvent.change(screen.getByLabelText("Structured finding records (JSON array)"), {
      target: { value: '{"records":[{"source_record_id":"fixture-001"}]}' },
    });
    await user.click(screen.getByRole("button", { name: "Import structured records" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("must be a JSON array");
    expect(importSpy).not.toHaveBeenCalled();
  });

  it("rejects duplicate source_record_id values without submitting", async () => {
    vi.spyOn(apiClient, "listAssessments").mockResolvedValue(ASSESSMENTS);
    const importSpy = vi.spyOn(apiClient, "createFindingImportBatch");

    await renderWithAuth(<SecurityIntelligencePage />, {
      role: "analyst",
      routePath: "/intelligence",
      initialEntries: ["/intelligence"],
    });
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Assessment"), "assessment-1");
    await user.type(screen.getByLabelText("Source name"), "approved-fixtures");
    fireEvent.change(screen.getByLabelText("Structured finding records (JSON array)"), {
      target: { value: JSON.stringify([
        { source_record_id: "same-id", title: "First finding", category: "configuration", severity: "medium", affected_component: "fixture API", description: "A sanitized first finding.", remediation_guidance: "Review the fixture configuration.", confidence: "tentative", confidence_basis: "One synthetic fixture observation." },
        { source_record_id: "same-id", title: "Second finding", category: "configuration", severity: "low", affected_component: "fixture API", description: "A sanitized second finding.", remediation_guidance: "Review the fixture configuration.", confidence: "tentative", confidence_basis: "Another synthetic fixture observation." },
      ]) },
    });
    await user.click(screen.getByRole("button", { name: "Import structured records" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Duplicate source_record_id");
    expect(importSpy).not.toHaveBeenCalled();
  });

  it("keeps viewers read-only", async () => {
    vi.spyOn(apiClient, "listAssessments").mockResolvedValue(ASSESSMENTS);

    await renderWithAuth(<SecurityIntelligencePage />, {
      role: "viewer",
      routePath: "/intelligence",
      initialEntries: ["/intelligence"],
    });

    expect(await screen.findByText(/Only analysts and administrators may import/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Import structured records" })).not.toBeInTheDocument();
  });
});
