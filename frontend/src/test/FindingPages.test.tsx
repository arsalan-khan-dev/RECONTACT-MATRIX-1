import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FindingDetailPage, FindingsPage } from "../features/findings/FindingPages";
import { apiClient, ApiClientError, setStoredToken } from "../lib/apiClient";
import type {
  AssessmentRead,
  FindingDetailRead,
  FindingEvidenceRead,
  FindingRead,
  PaginatedFindingsResponse,
  RiskSummaryRead,
} from "../types/phase3";
import { renderWithAuth } from "./testUtils";

const ASSESSMENT: AssessmentRead = {
  id: "assessment-1",
  target_id: "target-1",
  scope_policy_id: "policy-1",
  name: "Synthetic assessment",
  description: null,
  assessment_type: "web",
  status: "in_progress",
  notes: null,
  approved_by: null,
  approved_at: null,
  started_at: "2026-12-01T10:00:00Z",
  completed_at: null,
  cancelled_at: null,
  cancellation_reason: null,
  created_by: "analyst-1",
  updated_by: null,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

const FINDING: FindingRead = {
  id: "finding-1",
  assessment_id: ASSESSMENT.id,
  target_id: ASSESSMENT.target_id,
  title: "Synthetic header observation",
  category: "configuration",
  severity: "medium",
  status: "open",
  execution_mode: "synthetic",
  risk_priority: "p2",
  risk_score: "4.5",
  affected_component: "synthetic component",
  description: "A synthetic observation for interface testing.",
  remediation_guidance: "Review and update the documented configuration.",
  risk_rationale: null,
  reviewed_by: null,
  reviewed_at: null,
  created_by: "analyst-1",
  updated_by: null,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

const EVIDENCE: FindingEvidenceRead = {
  id: "evidence-1",
  finding_id: FINDING.id,
  evidence_reference: "synthetic-ref-1",
  evidence_type: "synthetic_observation",
  description: "Synthetic metadata note.",
  provenance: "manual_simulation",
  execution_mode: "synthetic",
  integrity_hash: "abcdef123456",
  created_by: "analyst-1",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

const DETAIL: FindingDetailRead = {
  ...FINDING,
  source_profile_id: "web-app-basics",
  source_fixture_id: "web-access-review",
  source_fixture_version: "1.0",
  evidence_items: [],
};
const PAGE: PaginatedFindingsResponse = { items: [FINDING], total: 1, limit: 10, offset: 0 };
const RISK: RiskSummaryRead = {
  target_id: null,
  assessment_id: null,
  total_findings: 1,
  total_evidence: 0,
  accepted_risk_count: 0,
  by_severity: { medium: 1 },
  by_status: { open: 1 },
  by_priority: { p2: 1 },
};

describe("Finding pages", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
  });

  it("lists findings, filters by category/status, and renders DB-backed risk distributions", async () => {
    const listSpy = vi.spyOn(apiClient, "listFindings").mockResolvedValue(PAGE);
    vi.spyOn(apiClient, "listAssessments").mockResolvedValue({
      items: [ASSESSMENT],
      total: 1,
      limit: 100,
      offset: 0,
    });
    vi.spyOn(apiClient, "getRiskSummary").mockResolvedValue(RISK);
    await renderWithAuth(<FindingsPage />, {
      role: "viewer",
      routePath: "/findings",
      initialEntries: ["/findings"],
    });
    expect(await screen.findByText(FINDING.title)).toBeInTheDocument();
    expect(screen.getByText("Total findings")).toBeInTheDocument();
    expect(screen.getByText("Risk Summary (database aggregates)")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Filter findings by status"), "open");
    await user.type(screen.getByLabelText("Filter findings by category"), "configuration");
    await waitFor(() =>
      expect(listSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ status: "open", category: "configuration" }),
      ),
    );
    expect(screen.queryByRole("button", { name: /add synthetic finding/i })).not.toBeInTheDocument();
  }, 30000);

  it("creates synthetic findings with analyst role and passes assessment and submitted metadata", async () => {
    vi.spyOn(apiClient, "listFindings").mockResolvedValue(PAGE);
    vi.spyOn(apiClient, "listAssessments").mockResolvedValue({
      items: [ASSESSMENT],
      total: 1,
      limit: 100,
      offset: 0,
    });
    vi.spyOn(apiClient, "getRiskSummary").mockResolvedValue(RISK);
    const createSpy = vi.spyOn(apiClient, "createFinding").mockResolvedValue(FINDING);
    await renderWithAuth(<FindingsPage />, {
      role: "analyst",
      routePath: "/findings",
      initialEntries: ["/findings"],
    });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /add synthetic finding/i }));
    await screen.findByText("Create Synthetic Finding");
    await user.type(screen.getByLabelText("Title"), "Synthetic session finding");
    await user.type(screen.getByLabelText("Category"), "configuration");
    await user.type(screen.getByLabelText("Affected component"), "demo setting");
    await user.type(screen.getByLabelText("Synthetic description"), "Synthetic issue for UI testing.");
    await user.type(screen.getByLabelText("Remediation guidance"), "Update the synthetic example.");
    await user.click(screen.getByRole("button", { name: /create finding/i }));
    await waitFor(() =>
      expect(createSpy).toHaveBeenCalledWith(
        ASSESSMENT.id,
        expect.objectContaining({
          title: "Synthetic session finding",
          category: "configuration",
          affected_component: "demo setting",
        }),
      ),
    );
  }, 30000);

  it("keeps finding details read-only for viewers", async () => {
    vi.spyOn(apiClient, "getFinding").mockResolvedValue(DETAIL);
    await renderWithAuth(<FindingDetailPage />, {
      role: "viewer",
      routePath: "/findings/:id",
      initialEntries: ["/findings/finding-1"],
    });
    expect(await screen.findByText(FINDING.title)).toBeInTheDocument();
    expect(screen.getByText("web-app-basics")).toBeInTheDocument();
    expect(screen.getByText("web-access-review")).toBeInTheDocument();
    expect(screen.getByText("1.0")).toBeInTheDocument();
    expect(screen.getAllByText("Read-Only (Viewer)").length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: /edit metadata/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /add metadata/i })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Next status")).not.toBeInTheDocument();
  }, 15000);

  it("changes finding status, permits admin risk acceptance only, and manages evidence metadata", async () => {
    let currentDetail = DETAIL;
    vi.spyOn(apiClient, "getFinding").mockImplementation(async () => currentDetail);
    const statusSpy = vi.spyOn(apiClient, "updateFindingStatus").mockResolvedValue({
      ...FINDING,
      status: "triaged",
    });
    const createEvidenceSpy = vi.spyOn(apiClient, "createFindingEvidence").mockImplementation(async (_id, payload) => {
      currentDetail = { ...currentDetail, evidence_items: [EVIDENCE] };
      return { ...EVIDENCE, ...payload };
    });
    const updateEvidenceSpy = vi.spyOn(apiClient, "updateFindingEvidence").mockImplementation(async (_id, payload) => {
      const updatedEvidence = { ...EVIDENCE, ...payload };
      currentDetail = { ...currentDetail, evidence_items: [updatedEvidence] };
      return updatedEvidence;
    });
    const deleteEvidenceSpy = vi.spyOn(apiClient, "deleteFindingEvidence").mockImplementation(async () => {
      currentDetail = { ...currentDetail, evidence_items: [] };
    });
    vi.spyOn(apiClient, "listFindings").mockResolvedValue(PAGE);
    vi.spyOn(apiClient, "getRiskSummary").mockResolvedValue(RISK);
    vi.spyOn(apiClient, "listAssessments").mockResolvedValue({
      items: [ASSESSMENT],
      total: 1,
      limit: 100,
      offset: 0,
    });

    const analystView = await renderWithAuth(<FindingDetailPage />, {
      role: "analyst",
      routePath: "/findings/:id",
      initialEntries: ["/findings/finding-1"],
    });
    const user = userEvent.setup();
    await screen.findByText(FINDING.title);
    await user.selectOptions(screen.getByLabelText("Next status"), "triaged");
    await user.click(screen.getByRole("button", { name: /update status/i }));
    await waitFor(() =>
      expect(statusSpy).toHaveBeenCalledWith("finding-1", { status: "triaged" }),
    );
    await user.click(screen.getByRole("button", { name: /add metadata/i }));
    await screen.findByText(/add synthetic evidence metadata/i);
    const evidenceReference = screen.getByLabelText(/evidence reference/i) as HTMLInputElement;
    await user.type(evidenceReference, "invalid reference");
    expect(evidenceReference.checkValidity()).toBe(false);
    await user.clear(evidenceReference);
    await user.type(evidenceReference, "synthetic-ref-2");
    expect(evidenceReference.checkValidity()).toBe(true);
    await user.type(screen.getByLabelText("Description"), "Another synthetic note.");
    await user.click(screen.getByRole("button", { name: /save metadata/i }));
    await waitFor(() => expect(createEvidenceSpy).toHaveBeenCalledWith(
      "finding-1",
      expect.objectContaining({
        evidence_reference: "synthetic-ref-2",
        provenance: "manual_simulation",
        generate_integrity_hash: true,
      }),
    ));
    analystView.unmount();

    currentDetail = { ...FINDING, status: "triaged", evidence_items: [EVIDENCE] };
    const adminView = await renderWithAuth(<FindingDetailPage />, {
      role: "admin",
      routePath: "/findings/:id",
      initialEntries: ["/findings/finding-1"],
    });
    await screen.findByText(FINDING.title);
    const adminUser = userEvent.setup();
    await adminUser.selectOptions(screen.getByLabelText("Next status"), "accepted_risk");
    expect(screen.getByLabelText(/risk acceptance rationale/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /update status/i })).toBeDisabled();
    await adminUser.type(screen.getByLabelText(/risk acceptance rationale/i), "Accepted for documented reasons.");
    expect(screen.getByRole("button", { name: /update status/i })).toBeEnabled();
    await adminUser.click(screen.getByRole("button", { name: /update status/i }));
    await waitFor(() =>
      expect(statusSpy).toHaveBeenCalledWith("finding-1", {
        status: "accepted_risk",
        risk_rationale: "Accepted for documented reasons.",
      }),
    );
    await adminUser.click(screen.getByRole("button", { name: /edit evidence synthetic-ref-1/i }));
    expect(await screen.findByText(/edit synthetic evidence metadata/i)).toBeInTheDocument();
    const evidenceDescription = screen.getByLabelText("Description");
    await adminUser.clear(evidenceDescription);
    await adminUser.type(evidenceDescription, "Updated synthetic evidence description.");
    await adminUser.click(screen.getByRole("button", { name: /save metadata/i }));
    await waitFor(() =>
      expect(updateEvidenceSpy).toHaveBeenCalledWith("evidence-1", {
        evidence_type: "synthetic_observation",
        description: "Updated synthetic evidence description.",
        provenance: "manual_simulation",
      }),
    );
    await adminUser.click(await screen.findByRole("button", { name: /delete evidence synthetic-ref-1/i }));
    await adminUser.click(screen.getByRole("button", { name: /delete metadata/i }));
    await waitFor(() => expect(deleteEvidenceSpy).toHaveBeenCalledWith("evidence-1"));
    adminView.unmount();

    const analystDetail = await renderWithAuth(<FindingDetailPage />, {
      role: "analyst",
      routePath: "/findings/:id",
      initialEntries: ["/findings/finding-1"],
    });
    await screen.findByText(FINDING.title);
    expect(screen.queryByRole("option", { name: "accepted risk" })).not.toBeInTheDocument();
    analystDetail.unmount();
  }, 15000);

  it("renders empty, loading, and permission-denied finding states", async () => {
    vi.spyOn(apiClient, "listFindings").mockResolvedValue({ ...PAGE, items: [], total: 0 });
    vi.spyOn(apiClient, "listAssessments").mockResolvedValue({ items: [], total: 0, limit: 100, offset: 0 });
    vi.spyOn(apiClient, "getRiskSummary").mockResolvedValue({ ...RISK, total_findings: 0, by_severity: {}, by_status: {}, by_priority: {} });
    await renderWithAuth(<FindingsPage />, { role: "viewer", routePath: "/findings", initialEntries: ["/findings"] });
    expect(await screen.findByText("No findings found")).toBeInTheDocument();

    vi.restoreAllMocks();
    setStoredToken(null);
    vi.spyOn(apiClient, "listFindings").mockRejectedValue(new ApiClientError("Forbidden", 403));
    vi.spyOn(apiClient, "listAssessments").mockResolvedValue({ items: [], total: 0, limit: 100, offset: 0 });
    vi.spyOn(apiClient, "getRiskSummary").mockResolvedValue(RISK);
    await renderWithAuth(<FindingsPage />, { role: "viewer", routePath: "/findings", initialEntries: ["/findings"] });
    expect(await screen.findByText(/access restricted \(403\)/i)).toBeInTheDocument();
  });

  it("shows a retryable error for non-permission list failures", async () => {
    vi.spyOn(apiClient, "listFindings").mockRejectedValue(new Error("Backend unavailable"));
    vi.spyOn(apiClient, "listAssessments").mockResolvedValue({ items: [], total: 0, limit: 100, offset: 0 });
    vi.spyOn(apiClient, "getRiskSummary").mockResolvedValue(RISK);
    await renderWithAuth(<FindingsPage />, { role: "viewer", routePath: "/findings", initialEntries: ["/findings"] });
    expect(await screen.findByText("Backend unavailable")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /retry/i })).toBeInTheDocument();
  });

  it("shows an explicit loading state while the list request is pending", async () => {
    vi.spyOn(apiClient, "listFindings").mockReturnValue(new Promise(() => {}));
    vi.spyOn(apiClient, "listAssessments").mockResolvedValue({ items: [], total: 0, limit: 100, offset: 0 });
    vi.spyOn(apiClient, "getRiskSummary").mockResolvedValue(RISK);
    await renderWithAuth(<FindingsPage />, { role: "viewer", routePath: "/findings", initialEntries: ["/findings"] });
    expect(await screen.findByLabelText("Loading table")).toBeInTheDocument();
  });
});
