import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthorizationRecordsPanel } from "../features/assessments/AuthorizationRecordsPanel";
import { FindingReviewQueuePage } from "../features/intelligence/SecurityIntelligencePages";
import { apiClient, ApiClientError, setStoredToken } from "../lib/apiClient";
import { renderWithAuth } from "./testUtils";

const PENDING_AUTHORIZATION = {
  id: "authorization-1",
  assessment_id: "assessment-1",
  authorization_reference: "AUTH-REFERENCE-1",
  authorized_hostnames: ["app.example.org"],
  evidence_metadata: { type: "authorization_letter" as const, sha256: undefined },
  ownership_verification_status: "pending" as const,
  authorized_party: "Example Security Team",
  purpose: "Authorized data-handling review",
  valid_from: "2026-12-01T10:00:00Z",
  valid_until: "2026-12-31T10:00:00Z",
  status: "pending",
  review_note: null,
  reviewed_by: null,
  reviewed_at: null,
  created_by: "analyst-user",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

const PENDING_REVIEW = {
  id: "review-item-1",
  finding_id: "finding-1",
  intelligence_run_id: null,
  recommendation_type: "manual_review" as const,
  summary: "Review the imported finding evidence and remediation notes.",
  status: "pending",
  decision: null,
  rationale: null,
};

describe("Phase 4 authorization and review workflows", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
  });

  it("allows analysts to create authorization reference records only", async () => {
    vi.spyOn(apiClient, "listAssessmentAuthorizations").mockResolvedValue([]);
    const createSpy = vi.spyOn(apiClient, "createAssessmentAuthorization").mockResolvedValue({
      ...PENDING_AUTHORIZATION,
      status: "pending",
    });
    await renderWithAuth(<AuthorizationRecordsPanel assessmentId="assessment-1" />, {
      role: "analyst",
      routePath: "/authorization",
      initialEntries: ["/authorization"],
    });
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Authorization reference"), "AUTH-NEW");
    await user.type(screen.getByLabelText("Evidence reference (identifier only)"), "AUTH-EVIDENCE-01");
    await user.type(screen.getByLabelText("Authorized hostnames (comma- or newline-separated)"), "app.example.org");
    await user.type(screen.getByLabelText("Evidence SHA-256 (optional)"), "a".repeat(64));
    await user.type(screen.getByLabelText("Authorized party"), "Example security unit");
    await user.type(screen.getByLabelText("Purpose"), "Review record governance");
    await user.type(screen.getByLabelText("Valid from"), "2026-12-01T10:00");
    await user.type(screen.getByLabelText("Valid until"), "2026-12-31T10:00");
    await user.click(screen.getByRole("button", { name: "Add pending record" }));
    await waitFor(() => expect(createSpy).toHaveBeenCalledWith(
      "assessment-1",
      expect.objectContaining({
        authorization_reference: "AUTH-NEW",
        evidence_reference: "AUTH-EVIDENCE-01",
        authorized_hostnames: ["app.example.org"],
        evidence_metadata: { type: "authorization_letter", sha256: "a".repeat(64) },
        authorized_party: "Example security unit",
      }),
    ));
  });

  it("binds local-fixture consent to the fixed built-in hostname", async () => {
    vi.spyOn(apiClient, "listAssessmentAuthorizations").mockResolvedValue([]);
    const createSpy = vi.spyOn(apiClient, "createAssessmentAuthorization").mockResolvedValue({
      ...PENDING_AUTHORIZATION,
      authorized_hostnames: ["controlled-fixture"],
      evidence_metadata: { type: "local_fixture_consent", sha256: undefined },
    });
    await renderWithAuth(<AuthorizationRecordsPanel assessmentId="assessment-1" />, {
      role: "analyst",
      routePath: "/authorization",
      initialEntries: ["/authorization"],
    });
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Authorization reference"), "LOCAL-CONSENT-01");
    await user.type(screen.getByLabelText("Evidence reference (identifier only)"), "USER-APPROVAL-01");
    await user.selectOptions(screen.getByLabelText("Evidence type"), "local_fixture_consent");
    expect(screen.getByText("controlled-fixture")).toBeInTheDocument();
    expect(screen.queryByLabelText("Authorized hostnames (comma- or newline-separated)")).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Authorized party"), "ReconTact built-in fixture");
    await user.type(screen.getByLabelText("Purpose"), "Bounded read-only fixture assessment");
    await user.type(screen.getByLabelText("Valid from"), "2026-12-14T16:00");
    await user.type(screen.getByLabelText("Valid until"), "2026-12-21T00:00");
    await user.click(screen.getByRole("button", { name: "Add pending record" }));
    await waitFor(() => expect(createSpy).toHaveBeenCalledWith(
      "assessment-1",
      expect.objectContaining({
        authorization_reference: "LOCAL-CONSENT-01",
        evidence_reference: "USER-APPROVAL-01",
        authorized_hostnames: ["controlled-fixture"],
        evidence_metadata: { type: "local_fixture_consent" },
      }),
    ));
  });

  it("displays field-level 422 validation errors, clears them on edit, and omits empty optional fields", async () => {
    vi.spyOn(apiClient, "listAssessmentAuthorizations").mockResolvedValue([]);
    const createSpy = vi
      .spyOn(apiClient, "createAssessmentAuthorization")
      .mockRejectedValueOnce(
        new ApiClientError("Request validation failed.", 422, "validation_error", [
          {
            loc: ["body", "authorized_hostnames"],
            msg: "Value error, Provide one exact hostname without scheme, path, wildcard, or port.",
            type: "value_error",
          },
          {
            loc: ["body", "evidence_reference"],
            msg: "Value error, evidence_reference must be a safe identifier, not a URL or file path.",
            type: "value_error",
          },
          {
            loc: ["body"],
            msg: "Value error, valid_until must be later than valid_from.",
            type: "value_error",
          },
        ]),
      );

    await renderWithAuth(<AuthorizationRecordsPanel assessmentId="assessment-1" />, {
      role: "analyst",
      routePath: "/authorization",
      initialEntries: ["/authorization"],
    });
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Authorization reference"), "AUTH-VAL-01");
    await user.type(screen.getByLabelText("Evidence reference (identifier only)"), "EVID-01");
    const hostInput = screen.getByLabelText("Authorized hostnames (comma- or newline-separated)");
    await user.type(hostInput, "https://auttokeys.com");
    await user.type(screen.getByLabelText("Authorized party"), "Operator");
    await user.type(screen.getByLabelText("Purpose"), "Verify validation error visibility");
    await user.type(screen.getByLabelText("Valid from"), "2026-12-15T10:00");
    await user.type(screen.getByLabelText("Valid until"), "2026-12-20T10:00");
    await user.click(screen.getByRole("button", { name: "Add pending record" }));

    expect(await screen.findByText("Authorization Action Failed")).toBeInTheDocument();
    expect(screen.getByText("valid_until must be later than valid_from.")).toBeInTheDocument();
    expect(
      screen.getByText("Provide one exact hostname without scheme, path, wildcard, or port."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("evidence_reference must be a safe identifier, not a URL or file path."),
    ).toBeInTheDocument();

    const sentPayload = createSpy.mock.calls[0][1];
    expect(sentPayload.evidence_metadata).toEqual({ type: "authorization_letter" });
    expect(sentPayload.valid_from).toMatch(/Z$/);
    expect(sentPayload.valid_until).toMatch(/Z$/);

    await user.clear(hostInput);
    await user.type(hostInput, "auttokeys.com");
    expect(
      screen.queryByText("Provide one exact hostname without scheme, path, wildcard, or port."),
    ).not.toBeInTheDocument();
    expect(
      screen.getByText("evidence_reference must be a safe identifier, not a URL or file path."),
    ).toBeInTheDocument();
  });

  it("allows a different admin to review a pending authorization record", async () => {
    vi.spyOn(apiClient, "listAssessmentAuthorizations").mockResolvedValue([PENDING_AUTHORIZATION]);
    const reviewSpy = vi.spyOn(apiClient, "reviewAuthorization").mockResolvedValue({
      ...PENDING_AUTHORIZATION,
      status: "approved",
      reviewed_by: "admin-user",
    });
    await renderWithAuth(<AuthorizationRecordsPanel assessmentId="assessment-1" />, {
      role: "admin",
      routePath: "/authorization",
      initialEntries: ["/authorization"],
    });
    expect(screen.queryByLabelText("Authorization reference")).not.toBeInTheDocument();
    expect(screen.getByLabelText(/Revocation reason/)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.type(
      await screen.findByLabelText("Review rationale (minimum 10 characters)"),
      "Reviewed the authorization reference.",
    );
    await user.click(screen.getByRole("button", { name: "Approve record" }));
    await waitFor(() => expect(reviewSpy).toHaveBeenCalledWith("authorization-1", {
      decision: "approve",
      review_note: "Reviewed the authorization reference.",
      ownership_verification: "verified",
    }));
  });

  it("allows only admins to decide pending review items", async () => {
    vi.spyOn(apiClient, "listReviewItems").mockResolvedValue({
      items: [PENDING_REVIEW],
      total: 1,
      limit: 100,
      offset: 0,
    });
    const decisionSpy = vi.spyOn(apiClient, "decideReviewItem").mockResolvedValue({
      ...PENDING_REVIEW,
      status: "approved",
      decision: "approve",
    });
    await renderWithAuth(<FindingReviewQueuePage />, {
      role: "admin",
      routePath: "/reviews",
      initialEntries: ["/reviews"],
    });
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/decision rationale/i), "Approved for remediation tracking.");
    await user.click(screen.getByRole("button", { name: "Approve record" }));
    await waitFor(() => expect(decisionSpy).toHaveBeenCalledWith("review-item-1", {
      decision: "approve",
      rationale: "Approved for remediation tracking.",
    }));
  });

  it("keeps viewers read-only in the review queue", async () => {
    vi.spyOn(apiClient, "listReviewItems").mockResolvedValue({
      items: [PENDING_REVIEW],
      total: 1,
      limit: 100,
      offset: 0,
    });
    await renderWithAuth(<FindingReviewQueuePage />, {
      role: "viewer",
      routePath: "/reviews",
      initialEntries: ["/reviews"],
    });
    expect(await screen.findByText("Read-only review queue")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve record" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reject record" })).not.toBeInTheDocument();
  });
});
