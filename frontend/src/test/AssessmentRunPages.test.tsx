import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  AssessmentRunDetailPage,
  AssessmentRunsPage,
} from "../features/runs/AssessmentRunPages";
import { apiClient, ApiClientError, setStoredToken } from "../lib/apiClient";
import type {
  AssessmentRunDetailRead,
  AssessmentRunEventRead,
  AssessmentRunRead,
  PaginatedAssessmentRunsResponse,
  PaginatedRunEventsResponse,
  RunDispatchResponse,
} from "../types/runs";
import { renderWithAuth } from "./testUtils";

const RUN: AssessmentRunRead = {
  id: "run-1",
  assessment_id: "assessment-1",
  assessment_name: "Synthetic web assessment",
  target_id: "target-1",
  run_number: 1,
  status: "approved",
  revision: 3,
  created_by: "analyst-1",
  submitted_by: "analyst-1",
  approved_by: "admin-1",
  approved_at: "2026-12-01T10:02:00Z",
  scope_policy_id: "policy-1",
  scope_policy_version: 2,
  authorization_id: "authorization-1",
  execution_mode: "synthetic",
  adapter_id: "synthetic.fixture.v1",
  local_fixture_id: null,
  profile_id: "synthetic_only",
  profile_version: "1",
  synthetic_fixture_id: "fixture-1",
  plan_hash: "a".repeat(64),
  correlation_id: "correlation-1",
  idempotency_key: "run-idempotency-1",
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
  updated_at: "2026-12-01T10:02:00Z",
};

const RUN_DETAIL: AssessmentRunDetailRead = {
  ...RUN,
  assessment_name: "Synthetic web assessment",
  target_id: "target-1",
  target_name: "Synthetic Lab",
  latest_approval: null,
};
const AUTHORIZED_CONFIG_RUN: AssessmentRunDetailRead = {
  ...RUN_DETAIL,
  execution_mode: "authorized_config",
  adapter_id: "authorized.https-config.v1",
  target_hostname: "app.example.org",
};

const RUN_LIST: PaginatedAssessmentRunsResponse = {
  items: [RUN],
  total: 1,
  limit: 20,
  offset: 0,
};

const EVENT: AssessmentRunEventRead = {
  id: "event-1",
  run_id: RUN.id,
  sequence_no: 2,
  event_type: "run.approved",
  previous_status: "pending_approval",
  new_status: "approved",
  actor_id: "admin-1",
  correlation_id: "correlation-1",
  payload: {},
  created_at: "2026-12-01T10:02:00Z",
};

const EVENT_LIST: PaginatedRunEventsResponse = {
  items: [EVENT],
  total: 1,
  limit: 25,
  offset: 0,
};

const DISPATCH: RunDispatchResponse = {
  run_id: RUN.id,
  run_status: "approved",
  run_revision: 3,
  dispatch: {
    id: "dispatch-1",
    run_id: RUN.id,
    task_name: "worker.health",
    plan_hash: RUN.plan_hash,
    status: "delivered",
    attempt_count: 1,
    available_at: "2026-12-01T10:03:00Z",
    correlation_id: "correlation-1",
    request_correlation_id: "request-correlation-1",
    requested_by: "admin-1",
    last_error_code: null,
    delivered_at: "2026-12-01T10:03:01Z",
    created_at: "2026-12-01T10:03:00Z",
    updated_at: "2026-12-01T10:03:01Z",
    attempts: [
      {
        id: "attempt-1",
        outbox_id: "dispatch-1",
        attempt_number: 1,
        request_type: "initial",
        idempotency_key: "dispatch-key-1",
        status: "delivered",
        requested_by: "admin-1",
        correlation_id: "correlation-1",
        request_correlation_id: "request-correlation-1",
        reason: null,
        failure_code: null,
        retry_of_attempt_id: null,
        created_at: "2026-12-01T10:03:00Z",
        completed_at: "2026-12-01T10:03:01Z",
      },
    ],
  },
};

describe("Assessment run pages", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
  });

  it("lists runs for an assessment with status filtering and read-only controls", async () => {
    const listSpy = vi.spyOn(apiClient, "listAssessmentRuns").mockResolvedValue(RUN_LIST);
    const user = userEvent.setup();

    await renderWithAuth(<AssessmentRunsPage />, {
      role: "viewer",
      routePath: "/runs",
      initialEntries: ["/runs?assessment_id=assessment-1"],
    });

    expect(await screen.findByRole("link", { name: "Run #1" })).toHaveAttribute("href", "/runs/run-1");
    expect(screen.getByRole("link", { name: "Synthetic web assessment" })).toHaveAttribute(
      "href",
      "/assessments/assessment-1",
    );
    expect(screen.getByText("Synthetic (data-only)")).toBeInTheDocument();
    expect(listSpy).toHaveBeenCalledWith(
      expect.objectContaining({ assessment_id: "assessment-1", limit: 20, offset: 0 }),
    );

    await user.selectOptions(screen.getByRole("combobox", { name: "Filter runs by status" }), "completed");
    await waitFor(() => {
      expect(listSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ assessment_id: "assessment-1", status: "completed", offset: 0 }),
      );
    });
    expect(screen.queryByRole("button", { name: /dispatch|retry|approve/i })).not.toBeInTheDocument();
  });

  it("shows event history and dispatch status without execution actions", async () => {
    vi.spyOn(apiClient, "getAssessmentRun").mockResolvedValue(RUN_DETAIL);
    vi.spyOn(apiClient, "listAssessmentRunEvents").mockResolvedValue(EVENT_LIST);
    vi.spyOn(apiClient, "getRunDispatchStatus").mockResolvedValue(DISPATCH);

    await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "viewer",
      routePath: "/runs/:runId",
      initialEntries: ["/runs/run-1"],
    });
    expect(await screen.findByRole("heading", { name: "Synthetic web assessment · Run #1" })).toBeInTheDocument();
    expect(await screen.findByText("run.approved")).toBeInTheDocument();
    expect(screen.getByText("Correlation ID: correlation-1")).toBeInTheDocument();
    expect(screen.getAllByText("delivered")).toHaveLength(2);
    expect(screen.getByText(/not evidence that an assessment executed/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /dispatch|retry|approve|start/i })).not.toBeInTheDocument();
  });

  it("shows the approved hostname and keeps dispatch unavailable unless the server enables the adapter", async () => {
      vi.spyOn(apiClient, "getAssessmentRun").mockResolvedValue(AUTHORIZED_CONFIG_RUN);
      vi.spyOn(apiClient, "listAssessmentRunEvents").mockResolvedValue(EVENT_LIST);
      vi.spyOn(apiClient, "getRunDispatchStatus").mockResolvedValue(DISPATCH);
      vi.spyOn(apiClient, "listAssessmentAdapters").mockResolvedValue([
        {
          adapter_id: "authorized.https-config.v1",
          execution_mode: "authorized_config",
          display_name: "Authorized HTTPS Configuration",
          enabled: false,
          network_boundary: "Exact approved hostname only",
          capabilities: ["https_configuration"],
          limitations: [],
        },
      ]);

      await renderWithAuth(<AssessmentRunDetailPage />, {
        role: "admin",
        routePath: "/runs/:runId",
        initialEntries: ["/runs/run-1"],
      });

      expect(await screen.findByText("app.example.org")).toBeInTheDocument();
      expect(screen.getByText(/active scope policy/i)).toBeInTheDocument();
      expect(screen.getByText(/does not explicitly enable authorized\.https-config\.v1/i)).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /dispatch authorized HTTPS configuration/i })).not.toBeInTheDocument();
  });

  it("treats a missing dispatch outbox as an empty state and renders an empty event list", async () => {
    vi.spyOn(apiClient, "getAssessmentRun").mockResolvedValue(RUN_DETAIL);
    vi.spyOn(apiClient, "listAssessmentRunEvents").mockResolvedValue({
      items: [],
      total: 0,
      limit: 25,
      offset: 0,
    });
    vi.spyOn(apiClient, "getRunDispatchStatus").mockRejectedValue(
      new ApiClientError("No dispatch outbox record exists for this run.", 404),
    );

    await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "analyst",
      routePath: "/runs/:runId",
      initialEntries: ["/runs/run-1"],
    });

    expect(await screen.findByText("No dispatch record")).toBeInTheDocument();
    expect(screen.getByText("No run events")).toBeInTheDocument();
  });

  it("shows 403 restrictions for event and dispatch status panels", async () => {
    vi.spyOn(apiClient, "getAssessmentRun").mockResolvedValue(RUN_DETAIL);
    vi.spyOn(apiClient, "listAssessmentRunEvents").mockRejectedValue(
      new ApiClientError("Forbidden", 403),
    );
    vi.spyOn(apiClient, "getRunDispatchStatus").mockRejectedValue(
      new ApiClientError("Forbidden", 403),
    );

    await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "viewer",
      routePath: "/runs/:runId",
      initialEntries: ["/runs/run-1"],
    });

    await waitFor(() => {
      expect(screen.getAllByText("Access Restricted (403)")).toHaveLength(2);
    });
  });

  it("renders 403 access denial for the run list", async () => {
    vi.spyOn(apiClient, "listAssessmentRuns").mockRejectedValue(new ApiClientError("Forbidden", 403));

    await renderWithAuth(<AssessmentRunsPage />, {
      role: "viewer",
      routePath: "/runs",
      initialEntries: ["/runs"],
    });
    expect(await screen.findByText("Access Restricted (403)")).toBeInTheDocument();
  });

  it("shows pause and resume only in their valid running and paused states", async () => {
    vi.spyOn(apiClient, "listAssessmentRunEvents").mockResolvedValue(EVENT_LIST);
    vi.spyOn(apiClient, "getRunDispatchStatus").mockRejectedValue(
      new ApiClientError("No dispatch outbox record exists for this run.", 404),
    );

    vi.spyOn(apiClient, "getAssessmentRun").mockResolvedValue({
      ...RUN_DETAIL,
      status: "running",
      revision: 8,
      updated_at: "2026-12-01T10:05:00Z",
    });
    const pauseSpy = vi.spyOn(apiClient, "pauseAssessmentRun").mockResolvedValue({
      ...RUN_DETAIL,
      status: "paused",
      revision: 9,
    });

    await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "admin",
      routePath: "/runs/:runId",
      initialEntries: ["/runs/run-1"],
    });

    const pauseButton = await screen.findByRole("button", { name: "Pause run" });
    expect(screen.queryByRole("button", { name: "Resume run" })).not.toBeInTheDocument();
    await userEvent.setup().click(pauseButton);
    await waitFor(() => {
      expect(pauseSpy).toHaveBeenCalledWith("run-1", {
        expected_revision: 8,
        expected_updated_at: "2026-12-01T10:05:00Z",
      });
    });
  });

  it("shows resume for paused runs and no pause/resume controls for invalid states", async () => {
    vi.spyOn(apiClient, "getAssessmentRun").mockResolvedValue({
      ...RUN_DETAIL,
      status: "paused",
      revision: 9,
    });
    vi.spyOn(apiClient, "listAssessmentRunEvents").mockResolvedValue(EVENT_LIST);
    vi.spyOn(apiClient, "getRunDispatchStatus").mockRejectedValue(
      new ApiClientError("No dispatch outbox record exists for this run.", 404),
    );
    const resumeSpy = vi.spyOn(apiClient, "resumeAssessmentRun").mockResolvedValue({
      ...RUN_DETAIL,
      status: "running",
      revision: 10,
    });

    const pausedView = await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "analyst",
      routePath: "/runs/:runId",
      initialEntries: ["/runs/run-1"],
    });

    await userEvent.setup().click(await screen.findByRole("button", { name: "Resume run" }));
    await waitFor(() => expect(resumeSpy).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: "Pause run" })).not.toBeInTheDocument();
    pausedView.unmount();

    vi.restoreAllMocks();
    vi.spyOn(apiClient, "getAssessmentRun").mockResolvedValue({ ...RUN_DETAIL, status: "approved" });
    vi.spyOn(apiClient, "listAssessmentRunEvents").mockResolvedValue(EVENT_LIST);
    vi.spyOn(apiClient, "getRunDispatchStatus").mockRejectedValue(
      new ApiClientError("No dispatch outbox record exists for this run.", 404),
    );
    await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "analyst",
      routePath: "/runs/:runId",
      initialEntries: ["/runs/run-1"],
    });
    expect(await screen.findAllByText("approved")).not.toHaveLength(0);
    expect(screen.queryByRole("button", { name: "Pause run" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Resume run" })).not.toBeInTheDocument();
  });

  it("renders pause API errors without claiming acknowledgement", async () => {
    vi.spyOn(apiClient, "getAssessmentRun").mockResolvedValue({
      ...RUN_DETAIL,
      status: "running",
      revision: 8,
    });
    vi.spyOn(apiClient, "listAssessmentRunEvents").mockResolvedValue(EVENT_LIST);
    vi.spyOn(apiClient, "getRunDispatchStatus").mockRejectedValue(
      new ApiClientError("No dispatch outbox record exists for this run.", 404),
    );
    vi.spyOn(apiClient, "pauseAssessmentRun").mockRejectedValue(
      new ApiClientError("Assessment run changed since it was loaded.", 409),
    );

    await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "admin",
      routePath: "/runs/:runId",
      initialEntries: ["/runs/run-1"],
    });
    await userEvent.setup().click(await screen.findByRole("button", { name: "Pause run" }));
    expect(await screen.findByText("Assessment run changed since it was loaded.")).toBeInTheDocument();
  });

  it("renders 403 and retryable error states on detail and list views", async () => {
    vi.spyOn(apiClient, "getAssessmentRun").mockRejectedValue(new ApiClientError("Forbidden", 403));
    const detail = await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "viewer",
      routePath: "/runs/:runId",
      initialEntries: ["/runs/run-1"],
    });
    expect(await screen.findByText("Access Restricted (403)")).toBeInTheDocument();
    detail.unmount();

    vi.restoreAllMocks();
    vi.spyOn(apiClient, "listAssessmentRuns").mockRejectedValue(new Error("Service unavailable"));
    await renderWithAuth(<AssessmentRunsPage />, {
      role: "analyst",
      routePath: "/runs",
      initialEntries: ["/runs"],
    });
    expect(await screen.findByText("Service unavailable")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /retry/i })).toBeInTheDocument();
  });
});
