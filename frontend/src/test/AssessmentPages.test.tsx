import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AssessmentDetailPage, AssessmentsPage } from "../features/assessments/AssessmentPages";
import { apiClient, ApiClientError, setStoredToken } from "../lib/apiClient";
import { UNIVERSAL_ASSESSMENT_MODULES, type TargetRead } from "../types/governance";
import type {
  AssessmentDetailRead,
  AssessmentRead,
  AssessmentSummaryRead,
  PaginatedAssessmentsResponse,
} from "../types/phase3";
import type { SyntheticProfileCatalogRead } from "../types/syntheticProfiles";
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
  created_by: "user-analyst-1",
  submitted_by: "user-analyst-1",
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

const PROFILE_CATALOG: SyntheticProfileCatalogRead = {
  catalog_version: "1.0",
  profiles: [
    {
      profile_id: "web-app-basics",
      name: "Web application basics",
      description: "Synthetic fixture records for UI testing.",
      version: "1.0",
      compatible_assessment_types: ["web", "hybrid"],
      execution_mode: "fixture_only",
      fixtures: [
        {
          fixture_id: "web-access-review",
          title: "Role-specific access review needed",
          category: "Authorization",
          severity: "high",
          risk_priority: "p1",
          risk_score: 8,
          affected_component: "synthetic-document-area",
          description: "Illustrative fixture only.",
          remediation_guidance: "Review the example policy.",
          origin: "synthetic_fixture",
        },
      ],
    },
  ],
};
const AUTHORIZED_CONFIG_ADAPTER = {
  adapter_id: "authorized.https-config.v1",
  execution_mode: "authorized_config",
  display_name: "Authorized HTTPS Configuration",
  enabled: true,
  network_boundary: "Exact approved hostname only",
  capabilities: ["https_configuration"],
  limitations: [],
};
const AUTHORIZED_LIVE_ADAPTER = {
  adapter_id: "authorized.live-http.v1",
  execution_mode: "authorized_live",
  display_name: "Authorized Live Web & API Assessment",
  enabled: true,
  network_boundary: "Pinned scope policy hostnames and path prefixes only",
  capabilities: ["http_security_headers", "tls_configuration"],
  limitations: [],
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
    expect(screen.getByText(/no external target execution is enabled/i)).toBeInTheDocument();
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
    await user.type(
      within(screen.getByRole("dialog")).getByLabelText(/Review rationale/),
      "Approved after scope review.",
    );
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(reviewSpy).toHaveBeenCalledWith(
      "assessment-1",
      expect.objectContaining({ decision: "approve", review_note: "Approved after scope review." }),
    ));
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
    const note = screen.getByLabelText(/review rationale/i);
    await user.type(note, "Needs a clearer scope");
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Reject" }));
    await waitFor(() =>
      expect(reviewSpy).toHaveBeenCalledWith(
        "assessment-1",
        expect.objectContaining({
          decision: "reject",
          review_note: "Needs a clearer scope",
          expected_updated_at: "2026-12-01T10:00:00Z",
        }),
      ),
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
    await user.click(
      await screen.findByRole("button", { name: /mark assessment in progress \(record only\)/i }),
    );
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

  it("creates an allowlisted synthetic run from an approved assessment", async () => {
    vi.spyOn(apiClient, "getAssessment").mockResolvedValue({
      ...DETAIL,
      status: "approved",
    });
    vi.spyOn(apiClient, "getAssessmentSummary").mockResolvedValue(SUMMARY);
    vi.spyOn(apiClient, "listAssessmentAuthorizations").mockResolvedValue([]);
    vi.spyOn(apiClient, "listSyntheticProfiles").mockResolvedValue(PROFILE_CATALOG);
    vi.spyOn(apiClient, "listAssessmentAdapters").mockResolvedValue([]);
    const createRunSpy = vi.spyOn(apiClient, "createAssessmentRun").mockResolvedValue({
      id: "run-1",
      assessment_id: "assessment-1",
      run_number: 1,
      status: "draft",
      revision: 1,
      created_by: "user-analyst-1",
      submitted_by: "user-analyst-1",
      approved_by: null,
      approved_at: null,
      scope_policy_id: "policy-1",
      scope_policy_version: 3,
      authorization_id: null,
      execution_mode: "synthetic",
      adapter_id: "synthetic.fixture.v1",
      local_fixture_id: null,
      profile_id: "synthetic_only",
      profile_version: "1",
      synthetic_fixture_id: "default-synthetic-fixture",
      plan_hash: "a".repeat(64),
      correlation_id: "correlation-1",
      idempotency_key: "idempotency-1",
      current_attempt: 0,
      requested_at: "2026-12-01T10:00:00Z",
      queued_at: null,
      started_at: null,
      paused_at: null,
      cancelling_at: null,
      cancelled_at: null,
      completed_at: null,
      deadline_at: null,
      cancel_reason: null,
      failure_code: null,
      created_at: "2026-12-01T10:00:00Z",
      updated_at: "2026-12-01T10:00:00Z",
      assessment_name: "Synthetic assessment",
      target_id: TARGET.id,
    });

    await renderWithAuth(<AssessmentDetailPage />, {
      role: "analyst",
      routePath: "/assessments/:id",
      initialEntries: ["/assessments/assessment-1"],
    });

    await userEvent.setup().click(
      await screen.findByRole("button", { name: "Create synthetic run" }),
    );
    await waitFor(() =>
      expect(createRunSpy).toHaveBeenCalledWith("assessment-1", {
        execution_mode: "synthetic",
        profile_id: "synthetic_only",
        profile_version: "1",
      }),
    );
  });

    it("offers authorized HTTPS configuration only when enabled and creates its exact mode plan", async () => {
      vi.spyOn(apiClient, "getAssessment").mockResolvedValue({ ...DETAIL, status: "approved" });
      vi.spyOn(apiClient, "getAssessmentSummary").mockResolvedValue(SUMMARY);
      vi.spyOn(apiClient, "listAssessmentAuthorizations").mockResolvedValue([]);
      vi.spyOn(apiClient, "listSyntheticProfiles").mockResolvedValue(PROFILE_CATALOG);
      vi.spyOn(apiClient, "listAssessmentAdapters").mockResolvedValue([AUTHORIZED_CONFIG_ADAPTER]);
      const createRunSpy = vi.spyOn(apiClient, "createAssessmentRun").mockResolvedValue({
        id: "run-authorized-config",
        assessment_id: "assessment-1",
        assessment_name: "Authorized config assessment",
        target_id: TARGET.id,
        run_number: 1,
        status: "draft",
        revision: 1,
        created_by: "user-analyst-1",
        submitted_by: "user-analyst-1",
        approved_by: null,
        approved_at: null,
        scope_policy_id: "policy-1",
        scope_policy_version: 3,
        authorization_id: "authorization-1",
        execution_mode: "authorized_config",
        adapter_id: "authorized.https-config.v1",
        local_fixture_id: null,
        profile_id: "",
        profile_version: "",
        synthetic_fixture_id: "",
        plan_hash: "b".repeat(64),
        correlation_id: "correlation-1",
        idempotency_key: "idempotency-1",
        current_attempt: 0,
        requested_at: "2026-12-01T10:00:00Z",
        queued_at: null,
        started_at: null,
        paused_at: null,
        cancelling_at: null,
        cancelled_at: null,
        completed_at: null,
        deadline_at: null,
        cancel_reason: null,
        failure_code: null,
        created_at: "2026-12-01T10:00:00Z",
        updated_at: "2026-12-01T10:00:00Z",
        target_hostname: "app.example.org",
      });

      await renderWithAuth(<AssessmentDetailPage />, {
        role: "analyst",
        routePath: "/assessments/:id",
        initialEntries: ["/assessments/assessment-1"],
      });

      const user = userEvent.setup();
      await user.selectOptions(
        await screen.findByRole("combobox", { name: "Assessment execution mode" }),
        "authorized_config",
      );
      expect(screen.getByText(/one read-only HTTPS GET to the exact approved hostname/i)).toBeInTheDocument();
      expect(screen.getByText(/ownership must be independently verified/i)).toBeInTheDocument();
      expect(screen.getByText(/internal-only network with no external egress/i)).toBeInTheDocument();
      expect(screen.getByText(/separately reviewed egress path/i)).toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "Create authorized HTTPS configuration run" }));

      await waitFor(() => {
        expect(createRunSpy).toHaveBeenCalledWith("assessment-1", {
          execution_mode: "authorized_config",
        });
      });
    });

    it("keeps authorized HTTPS configuration unavailable when the server catalog disables it", async () => {
      vi.spyOn(apiClient, "getAssessment").mockResolvedValue({ ...DETAIL, status: "approved" });
      vi.spyOn(apiClient, "getAssessmentSummary").mockResolvedValue(SUMMARY);
      vi.spyOn(apiClient, "listAssessmentAuthorizations").mockResolvedValue([]);
      vi.spyOn(apiClient, "listSyntheticProfiles").mockResolvedValue(PROFILE_CATALOG);
      vi.spyOn(apiClient, "listAssessmentAdapters").mockResolvedValue([
        { ...AUTHORIZED_CONFIG_ADAPTER, enabled: false },
      ]);

      await renderWithAuth(<AssessmentDetailPage />, {
        role: "analyst",
        routePath: "/assessments/:id",
        initialEntries: ["/assessments/assessment-1"],
      });

      expect(
        await screen.findByRole("option", {
          name: "Authorized HTTPS Configuration (not enabled by server)",
        }),
      ).toBeDisabled();
    });

    it("offers authorized live assessment with module selection and execution plan review when enabled", async () => {
      vi.spyOn(apiClient, "getAssessment").mockResolvedValue({ ...DETAIL, status: "approved" });
      vi.spyOn(apiClient, "getAssessmentSummary").mockResolvedValue(SUMMARY);
      vi.spyOn(apiClient, "listAssessmentAuthorizations").mockResolvedValue([]);
      vi.spyOn(apiClient, "listSyntheticProfiles").mockResolvedValue(PROFILE_CATALOG);
      vi.spyOn(apiClient, "listAssessmentAdapters").mockResolvedValue([AUTHORIZED_LIVE_ADAPTER]);
      vi.spyOn(apiClient, "getTarget").mockResolvedValue({
        ...TARGET,
        base_url: "https://app.example.org",
        active_scope_policy: DETAIL.pinned_scope_policy,
      });
      vi.spyOn(apiClient, "listScopePolicies").mockResolvedValue([
        {
          ...DETAIL.pinned_scope_policy,
          target_id: TARGET.id,
          allowed_lab_identifiers: ["lab-01"],
          allowed_hostnames: ["app.example.org"],
          allowed_path_prefixes: ["/api", "/health"],
          excluded_paths: ["/admin", "/internal"],
          created_by: "user-admin-1",
          reviewed_by: "user-admin-1",
          reviewed_at: "2026-12-01T10:00:00Z",
          review_note: "Approved",
          revoked_by: null,
          revoked_at: null,
          revocation_reason: null,
          created_at: "2026-12-01T10:00:00Z",
          updated_at: "2026-12-01T10:00:00Z",
        },
      ]);
      const createRunSpy = vi.spyOn(apiClient, "createAssessmentRun").mockResolvedValue({
        id: "run-authorized-live",
        assessment_id: "assessment-1",
        assessment_name: "Authorized live assessment",
        target_id: TARGET.id,
        run_number: 1,
        status: "draft",
        revision: 1,
        created_by: "user-analyst-1",
        submitted_by: "user-analyst-1",
        approved_by: null,
        approved_at: null,
        scope_policy_id: "policy-1",
        scope_policy_version: 3,
        authorization_id: "authorization-1",
        execution_mode: "authorized_live" as never,
        adapter_id: "authorized.live-http.v1",
        local_fixture_id: null,
        profile_id: "",
        profile_version: "",
        synthetic_fixture_id: "",
        plan_hash: "c".repeat(64),
        correlation_id: "correlation-1",
        idempotency_key: "idempotency-1",
        current_attempt: 0,
        requested_at: "2026-12-01T10:00:00Z",
        queued_at: null,
        started_at: null,
        paused_at: null,
        cancelling_at: null,
        cancelled_at: null,
        completed_at: null,
        deadline_at: null,
        cancel_reason: null,
        failure_code: null,
        created_at: "2026-12-01T10:00:00Z",
        updated_at: "2026-12-01T10:00:00Z",
      });

      await renderWithAuth(<AssessmentDetailPage />, {
        role: "analyst",
        routePath: "/assessments/:id",
        initialEntries: ["/assessments/assessment-1"],
      });

      const user = userEvent.setup();
      await user.selectOptions(
        await screen.findByRole("combobox", { name: "Assessment execution mode" }),
        "authorized_live",
      );

      for (const mod of UNIVERSAL_ASSESSMENT_MODULES) {
        expect(screen.getByRole("checkbox", { name: new RegExp(mod.label, "i") })).toBeChecked();
      }

      const planReview = await screen.findByLabelText("Execution Plan Review");
      expect(screen.queryByRole("button", { name: /start record workflow/i })).not.toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: /mark assessment in progress \(record only\)/i }),
      ).toBeInTheDocument();
      expect(within(planReview).getByText(/Synthetic Lab \(https:\/\/app\.example\.org\)/i)).toBeInTheDocument();
      expect(within(planReview).getByText(/v3 \(active, approved\)/i)).toBeInTheDocument();
      expect(await within(planReview).findByText("/api, /health")).toBeInTheDocument();
      expect(within(planReview).getByText("/admin, /internal")).toBeInTheDocument();
      expect(within(planReview).getByText(/1 req\/s/i)).toBeInTheDocument();

      await user.click(screen.getByRole("checkbox", { name: /Safe Endpoint Discovery/i }));
      await user.click(screen.getByRole("button", { name: "Create authorized live assessment run" }));

      await waitFor(() => {
        expect(createRunSpy).toHaveBeenCalledWith("assessment-1", {
          execution_mode: "authorized_live",
          selected_modules: UNIVERSAL_ASSESSMENT_MODULES.filter(
            (mod) => mod.id !== "safe_endpoint_discovery",
          ).map((mod) => mod.id),
        });
      });
    });

    it("keeps authorized live assessment unavailable when the server catalog disables it", async () => {
      vi.spyOn(apiClient, "getAssessment").mockResolvedValue({ ...DETAIL, status: "approved" });
      vi.spyOn(apiClient, "getAssessmentSummary").mockResolvedValue(SUMMARY);
      vi.spyOn(apiClient, "listAssessmentAuthorizations").mockResolvedValue([]);
      vi.spyOn(apiClient, "listSyntheticProfiles").mockResolvedValue(PROFILE_CATALOG);
      vi.spyOn(apiClient, "listAssessmentAdapters").mockResolvedValue([
        { ...AUTHORIZED_LIVE_ADAPTER, enabled: false },
      ]);

      await renderWithAuth(<AssessmentDetailPage />, {
        role: "analyst",
        routePath: "/assessments/:id",
        initialEntries: ["/assessments/assessment-1"],
      });

      expect(
        await screen.findByRole("option", {
          name: "Authorized Live Web & API Assessment (not enabled by server)",
        }),
      ).toBeDisabled();
    });

  it("applies a data-only profile and links the findings into review", async () => {
    vi.spyOn(apiClient, "getAssessment").mockResolvedValue(DRAFT_DETAIL);
    vi.spyOn(apiClient, "getAssessmentSummary").mockResolvedValue(SUMMARY);
    vi.spyOn(apiClient, "listAssessmentAuthorizations").mockResolvedValue([]);
    vi.spyOn(apiClient, "listSyntheticProfiles").mockResolvedValue(PROFILE_CATALOG);
    const applySpy = vi.spyOn(apiClient, "applySyntheticProfile").mockResolvedValue({
      assessment_id: "assessment-1",
      profile_id: "web-app-basics",
      profile_version: "1.0",
      fixture_count: 1,
      created_count: 1,
      findings: [],
    });

    await renderWithAuth(<AssessmentDetailPage />, {
      role: "analyst",
      routePath: "/assessments/:id",
      initialEntries: ["/assessments/assessment-1"],
    });
    const user = userEvent.setup();
    expect(await screen.findByText("Role-specific access review needed")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add synthetic fixtures" }));

    await waitFor(() =>
      expect(applySpy).toHaveBeenCalledWith("assessment-1", {
        profile_id: "web-app-basics",
      }),
    );
    expect(await screen.findByText("Added 1 synthetic finding fixtures.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Review findings" })).toHaveAttribute(
      "href",
      "/findings?assessment_id=assessment-1",
    );
  });

  it("clears stale Lifecycle Action Failed error when retrying authorized_live run creation", async () => {
    vi.spyOn(apiClient, "getAssessment").mockResolvedValue({
      ...DETAIL,
      status: "approved",
    });
    vi.spyOn(apiClient, "getAssessmentSummary").mockResolvedValue({
      ...SUMMARY,
      status: "approved",
    });
    vi.spyOn(apiClient, "listAssessmentAuthorizations").mockResolvedValue([
      {
        id: "auth-1",
        authorization_reference: "AUTH-LIVE-01",
        evidence_reference: "EVID-LIVE-01",
        authorized_party: "Operator",
        purpose: "Authorized live assessment",
        valid_from: "2026-12-01T00:00:00Z",
        valid_until: "2027-01-01T00:00:00Z",
        authorized_hostnames: ["auttokeys.com"],
        ownership_verification_status: "verified",
        evidence_metadata: { type: "authorization_letter" },
        status: "approved",
        created_by: "user-analyst-1",
        reviewed_by: "user-admin-1",
        reviewed_at: "2026-12-01T11:00:00Z",
        review_note: "Verified",
        created_at: "2026-12-01T10:00:00Z",
        updated_at: "2026-12-01T11:00:00Z",
      },
    ]);
    vi.spyOn(apiClient, "listSyntheticProfiles").mockResolvedValue(PROFILE_CATALOG);
    vi.spyOn(apiClient, "getTarget").mockResolvedValue({
      ...TARGET,
      base_url: "https://auttokeys.com",
      active_scope_policy: DETAIL.pinned_scope_policy,
    });
    vi.spyOn(apiClient, "listScopePolicies").mockResolvedValue([
      {
        ...DETAIL.pinned_scope_policy,
        target_id: TARGET.id,
        allowed_lab_identifiers: ["lab-01"],
        allowed_hostnames: ["auttokeys.com"],
        allowed_path_prefixes: ["/"],
        excluded_paths: ["/admin"],
        created_by: "user-admin-1",
        reviewed_by: "user-admin-1",
        reviewed_at: "2026-12-01T10:00:00Z",
        review_note: "Approved",
        revoked_by: null,
        revoked_at: null,
        revocation_reason: null,
        created_at: "2026-12-01T10:00:00Z",
        updated_at: "2026-12-01T10:00:00Z",
      },
    ]);
    vi.spyOn(apiClient, "listAssessmentAdapters").mockResolvedValue([AUTHORIZED_LIVE_ADAPTER]);

    const createSpy = vi
      .spyOn(apiClient, "createAssessmentRun")
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce({
        id: "run-live-1",
        assessment_id: "assessment-1",
        assessment_name: "Authorized live assessment",
        target_id: TARGET.id,
        run_number: 1,
        status: "draft",
        revision: 1,
        created_by: "user-admin-1",
        submitted_by: "user-admin-1",
        approved_by: null,
        approved_at: null,
        scope_policy_id: "policy-1",
        scope_policy_version: 3,
        authorization_id: "auth-1",
        execution_mode: "authorized_live" as never,
        adapter_id: "authorized.live-http.v1",
        local_fixture_id: null,
        profile_id: "",
        profile_version: "",
        synthetic_fixture_id: "",
        plan_hash: "a".repeat(64),
        correlation_id: "corr-1",
        idempotency_key: "idem-12345678",
        current_attempt: 0,
        requested_at: "2026-12-15T08:00:00Z",
        queued_at: null,
        started_at: null,
        paused_at: null,
        cancelling_at: null,
        cancelled_at: null,
        completed_at: null,
        deadline_at: null,
        cancel_reason: null,
        failure_code: null,
        created_at: "2026-12-15T08:00:00Z",
        updated_at: "2026-12-15T08:00:00Z",
      });

    await renderWithAuth(<AssessmentDetailPage />, {
      role: "admin",
      routePath: "/assessments/:id",
      initialEntries: ["/assessments/assessment-1"],
    });
    const user = userEvent.setup();
    const modeSelect = await screen.findByRole("combobox", {
      name: "Assessment execution mode",
    });
    await user.selectOptions(modeSelect, "authorized_live");

    const createBtn = await screen.findByRole("button", {
      name: "Create authorized live assessment run",
    });
    await user.click(createBtn);
    expect(await screen.findByText("Run Creation Failed")).toBeInTheDocument();
    expect(screen.queryByText("Lifecycle Action Failed")).not.toBeInTheDocument();
    expect(screen.getByText("Failed to fetch")).toBeInTheDocument();

    await user.click(createBtn);
    await waitFor(() =>
      expect(createSpy).toHaveBeenLastCalledWith("assessment-1", {
        execution_mode: "authorized_live",
        selected_modules: UNIVERSAL_ASSESSMENT_MODULES.map((m) => m.id),
      }),
    );
    await waitFor(() =>
      expect(screen.queryByText("Run Creation Failed")).not.toBeInTheDocument(),
    );
  });
});
