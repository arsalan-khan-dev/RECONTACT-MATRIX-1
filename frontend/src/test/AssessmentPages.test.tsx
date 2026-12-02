import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AssessmentDetailPage, AssessmentsPage } from "../features/assessments/AssessmentPages";
import { apiClient, ApiClientError, setStoredToken } from "../lib/apiClient";
import type { TargetRead } from "../types/governance";
import type {
  AssessmentDetailRead,
  AssessmentRead,
  AssessmentSummaryRead,
  PaginatedAssessmentsResponse,
} from "../types/phase3";
import { renderWithAuth } from "./testUtils";

const TARGET: TargetRead = {
  id: "target-1",
  name: "Synthetic Lab",
  description: null,
  target_type: "web",
  base_url: "http://synthetic.invalid",
  lab_reference: "lab-01",
  authorization_reference: "AUTH-01",
  authorization_confirmed: true,
  status: "active",
  created_by: "user-admin-1",
  updated_by: null,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

const ASSESSMENT: AssessmentRead = {
  id: "assessment-1",
  target_id: TARGET.id,
  scope_policy_id: "policy-1",
  name: "Synthetic assessment",
  description: null,
  assessment_type: "web",
  status: "draft",
  notes: null,
  approved_by: null,
  approved_at: null,
  started_at: null,
  completed_at: null,
  cancelled_at: null,
  cancellation_reason: null,
  created_by: "user-admin-1",
  updated_by: null,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

const DETAIL: AssessmentDetailRead = {
  ...ASSESSMENT,
  status: "pending_approval",
  target_name: TARGET.name,
  pinned_scope_policy: {
    id: "policy-1",
    version: 3,
    authorization_status: "approved",
    policy_status: "active",
    expires_at: "2027-01-01T00:00:00Z",
    max_requests_per_sec: 1,
    scan_intensity: "conservative",
  },
};
const DRAFT_DETAIL: AssessmentDetailRead = {
  ...DETAIL,
  status: "draft",
};

const ASSESSMENT_LIST: PaginatedAssessmentsResponse = {
  items: [ASSESSMENT],
  total: 1,
  limit: 10,
  offset: 0,
};

const SUMMARY: AssessmentSummaryRead = {
  assessment_id: ASSESSMENT.id,
  status: "pending_approval",
  total_findings: 2,
  total_evidence: 1,
  by_severity: { high: 1, low: 1 },
  by_status: { open: 2 },
};

describe("Assessment pages", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
  });

  it("lists and filters records, and creates a draft assessment", async () => {
    const listSpy = vi.spyOn(apiClient, "listAssessments").mockResolvedValue(ASSESSMENT_LIST);
    vi.spyOn(apiClient, "listTargets").mockResolvedValue({
      items: [TARGET],
      total: 1,
      limit: 100,
      offset: 0,
    });
    const createSpy = vi.spyOn(apiClient, "createAssessment").mockResolvedValue(ASSESSMENT);

    await renderWithAuth(<AssessmentsPage />, {
      role: "analyst",
      routePath: "/assessments",
      initialEntries: ["/assessments"],
    });

    expect(await screen.findByText("Synthetic assessment")).toBeInTheDocument();
    expect(screen.getByText(/do not start automated scanning/i)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Filter assessments by status"), "draft");
    await waitFor(() => expect(listSpy).toHaveBeenLastCalledWith(expect.objectContaining({ status: "draft" })));

    await user.click(screen.getByRole("button", { name: /create assessment/i }));
    await user.type(screen.getByLabelText("Assessment Name"), "New synthetic run");
    await user.click(screen.getByRole("button", { name: /create draft assessment/i }));
    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith(
        expect.objectContaining({ target_id: TARGET.id, name: "New synthetic run", assessment_type: "web" }),
      );
    });
  });

  it("shows admin review controls and approves pending assessments", async () => {
    vi.spyOn(apiClient, "getAssessment").mockResolvedValue(DETAIL);
    vi.spyOn(apiClient, "getAssessmentSummary").mockResolvedValue(SUMMARY);
    const reviewSpy = vi.spyOn(apiClient, "reviewAssessment").mockResolvedValue({
      ...ASSESSMENT,
      status: "approved",
    });
    await renderWithAuth(<AssessmentDetailPage />, {
      role: "admin",
      routePath: "/assessments/:id",
      initialEntries: ["/assessments/assessment-1"],
    });

    expect(await screen.findByText("Pinned Scope Policy")).toBeInTheDocument();
    expect(screen.getByText(/Synthetic Lab/)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Approve" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(reviewSpy).toHaveBeenCalledWith("assessment-1", { decision: "approve" }));
  });

  it("allows rejecting with a review note and hides review controls from analysts and viewers", async () => {
    vi.spyOn(apiClient, "getAssessment").mockResolvedValue(DETAIL);
    vi.spyOn(apiClient, "getAssessmentSummary").mockResolvedValue(SUMMARY);
    const reviewSpy = vi.spyOn(apiClient, "reviewAssessment").mockResolvedValue(ASSESSMENT);
    const user = userEvent.setup();
    const adminView = await renderWithAuth(<AssessmentDetailPage />, {
      role: "admin",
      routePath: "/assessments/:id",
      initialEntries: ["/assessments/assessment-1"],
    });
    await user.click(await screen.findByRole("button", { name: "Reject" }));
    const note = screen.getByLabelText(/review note/i);
    await user.type(note, "Needs a clearer scope");
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Reject" }));
    await waitFor(() =>
      expect(reviewSpy).toHaveBeenCalledWith("assessment-1", {
        decision: "reject",
        review_note: "Needs a clearer scope",
      }),
    );
    adminView.unmount();

    const analystView = await renderWithAuth(<AssessmentDetailPage />, {
      role: "analyst",
      routePath: "/assessments/:id",
      initialEntries: ["/assessments/assessment-1"],
    });
    expect(screen.queryByText("Read-Only (Viewer)")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reject" })).not.toBeInTheDocument();
    analystView.unmount();

    await renderWithAuth(<AssessmentsPage />, {
      role: "viewer",
      routePath: "/assessments",
      initialEntries: ["/assessments"],
    });
    expect(await screen.findByText("Read-Only (Viewer)")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /create assessment/i })).not.toBeInTheDocument();
  });

  it("submits a draft for approval and displays 403 denial responses", async () => {
    vi.spyOn(apiClient, "getAssessment").mockResolvedValue(DRAFT_DETAIL);
    vi.spyOn(apiClient, "getAssessmentSummary").mockResolvedValue(SUMMARY);
    const submitSpy = vi.spyOn(apiClient, "submitAssessment").mockResolvedValue({
      ...ASSESSMENT,
      status: "pending_approval",
    });
    await renderWithAuth(<AssessmentDetailPage />, {
      role: "analyst",
      routePath: "/assessments/:id",
      initialEntries: ["/assessments/assessment-1"],
    });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /submit for approval/i }));
    await waitFor(() => expect(submitSpy).toHaveBeenCalledWith("assessment-1"));

    vi.restoreAllMocks();
    setStoredToken(null);
    vi.spyOn(apiClient, "listAssessments").mockRejectedValue(new ApiClientError("Forbidden", 403));
    vi.spyOn(apiClient, "listTargets").mockResolvedValue({ items: [], total: 0, limit: 100, offset: 0 });
    await renderWithAuth(<AssessmentsPage />, {
      role: "viewer",
      routePath: "/assessments",
      initialEntries: ["/assessments"],
    });
    expect(await screen.findByText(/access restricted \(403\)/i)).toBeInTheDocument();
  });

  it("supports start, complete, and cancel lifecycle actions", async () => {
    let currentStatus: AssessmentRead["status"] = "approved";
    vi.spyOn(apiClient, "getAssessment").mockImplementation(async () => ({
      ...DETAIL,
      status: currentStatus,
    }));
    vi.spyOn(apiClient, "getAssessmentSummary").mockResolvedValue(SUMMARY);
    const startSpy = vi.spyOn(apiClient, "startAssessment").mockImplementation(async () => {
      currentStatus = "in_progress";
      return { ...ASSESSMENT, status: currentStatus };
    });
    const completeSpy = vi.spyOn(apiClient, "completeAssessment").mockImplementation(async () => {
      currentStatus = "completed";
      return { ...ASSESSMENT, status: currentStatus };
    });
    const cancelSpy = vi.spyOn(apiClient, "cancelAssessment").mockImplementation(async () => {
      currentStatus = "cancelled";
      return { ...ASSESSMENT, status: currentStatus };
    });
    const user = userEvent.setup();
    const page = await renderWithAuth(<AssessmentDetailPage />, {
      role: "analyst",
      routePath: "/assessments/:id",
      initialEntries: ["/assessments/assessment-1"],
    });
    await user.click(await screen.findByRole("button", { name: /start record workflow/i }));
    await waitFor(() => expect(startSpy).toHaveBeenCalledWith("assessment-1"));
    await user.click(await screen.findByRole("button", { name: "Complete" }));
    await waitFor(() => expect(completeSpy).toHaveBeenCalledWith("assessment-1"));
    page.unmount();

    currentStatus = "draft";
    await renderWithAuth(<AssessmentDetailPage />, {
      role: "analyst",
      routePath: "/assessments/:id",
      initialEntries: ["/assessments/assessment-1"],
    });
    await user.click(await screen.findByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(cancelSpy).toHaveBeenCalledWith("assessment-1"));
  });
});
