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
import { UNIVERSAL_ASSESSMENT_MODULES } from "../types/governance";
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
const STALE_CONTROLLED_LOCAL_RUN: AssessmentRunDetailRead = {
  ...RUN_DETAIL,
  status: "running",
  execution_mode: "controlled_local",
  adapter_id: "controlled-local.metadata.v1",
  local_fixture_id: "controlled_web_api_v1",
  deadline_at: "2020-12-01T10:00:00Z",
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

  it("allows only an Admin to recover an expired controlled-local run through the audited API", async () => {
    vi.spyOn(apiClient, "getAssessmentRun").mockResolvedValue(STALE_CONTROLLED_LOCAL_RUN);
    vi.spyOn(apiClient, "listAssessmentRunEvents").mockResolvedValue(EVENT_LIST);
    vi.spyOn(apiClient, "getRunDispatchStatus").mockResolvedValue(DISPATCH);
    const recoverSpy = vi
      .spyOn(apiClient, "recoverStaleAssessmentRun")
      .mockResolvedValue({
        ...STALE_CONTROLLED_LOCAL_RUN,
        status: "failed",
        failure_code: "worker_lost_after_deadline",
      });
    const user = userEvent.setup();

    await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "admin",
      routePath: "/runs/:runId",
      initialEntries: ["/runs/run-1"],
    });

    const recoveryButton = await screen.findByRole("button", { name: "Recover expired run" });
    await user.click(recoveryButton);
    await waitFor(() => {
      expect(recoverSpy).toHaveBeenCalledWith(
        "run-1",
        { reason: "Worker task exited after the controlled-local execution deadline." },
      );
    });
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Expired run marked failed after worker inactivity was verified.",
    );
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

  it("explicitly shows 'No live requests made' and separated evidence counts when actual_requests_made is 0", async () => {
    vi.spyOn(apiClient, "getAssessmentRun").mockResolvedValue({
      ...RUN_DETAIL,
      status: "completed",
      result_summary: {
        execution_mode: "synthetic",
        provenance: "synthetic_fixture",
        network_interaction: false,
        actual_requests_made: 0,
        successful_requests: 0,
        failed_requests: 0,
        skipped_requests: 2,
        live_evidence_count: 0,
        inferred_findings_count: 1,
        fixture_only_checks_count: 4,
      },
    });
    vi.spyOn(apiClient, "listAssessmentRunEvents").mockResolvedValue(EVENT_LIST);
    vi.spyOn(apiClient, "getRunDispatchStatus").mockResolvedValue(DISPATCH);

    await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "analyst",
      routePath: "/runs/:runId",
      initialEntries: ["/runs/run-1"],
    });

    expect(await screen.findByText("No live requests made")).toBeInTheDocument();
    expect(screen.getByText(/Actual requests made:/i).parentElement).toHaveTextContent("Actual requests made: 0");
    expect(screen.getByText(/Successful requests:/i).parentElement).toHaveTextContent("Successful requests: 0");
    expect(screen.getByText(/Failed requests:/i).parentElement).toHaveTextContent("Failed requests: 0");
    expect(screen.getByText(/Skipped requests:/i).parentElement).toHaveTextContent("Skipped requests: 2");
    expect(screen.getByText(/Live evidence:/i).parentElement).toHaveTextContent("Live evidence: 0");
    expect(screen.getByText(/Inferred findings:/i).parentElement).toHaveTextContent("Inferred findings: 1");
    expect(screen.getByText(/Fixture-only checks:/i).parentElement).toHaveTextContent("Fixture-only checks: 4");
  });

  it("renders the requests_executed table and omits 'No live requests made' when live requests were executed", async () => {
    vi.spyOn(apiClient, "getAssessmentRun").mockResolvedValue({
      ...RUN_DETAIL,
      status: "completed",
      execution_mode: "authorized_live" as never,
      adapter_id: "authorized.live-http.v1",
      result_summary: {
        execution_mode: "authorized_live",
        provenance: "live_http_observation",
        network_interaction: true,
        actual_requests_made: 2,
        successful_requests: 1,
        failed_requests: 1,
        skipped_requests: 1,
        live_evidence_count: 3,
        inferred_findings_count: 0,
        fixture_only_checks_count: 0,
        requests_executed: [
          {
            method: "GET",
            url: "https://app.example.org/api/health",
            status_code: 200,
            outcome: "success",
            reason: "200 OK",
            elapsed_ms: 42,
          },
          {
            method: "GET",
            url: "https://app.example.org/openapi.json",
            status_code: 404,
            outcome: "failed",
            reason: "Not found",
            elapsed_ms: 19,
          },
        ],
      },
    });
    vi.spyOn(apiClient, "listAssessmentRunEvents").mockResolvedValue(EVENT_LIST);
    vi.spyOn(apiClient, "getRunDispatchStatus").mockResolvedValue(DISPATCH);
    vi.spyOn(apiClient, "listAssessmentAdapters").mockResolvedValue([
      {
        adapter_id: "authorized.live-http.v1",
        execution_mode: "authorized_live",
        display_name: "Authorized Live Web & API Assessment",
        enabled: true,
        network_boundary: "Pinned scope policy",
        capabilities: ["http_security_headers"],
        limitations: [],
      },
    ]);

    await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "analyst",
      routePath: "/runs/:runId",
      initialEntries: ["/runs/run-1"],
    });

    expect(await screen.findByText("https://app.example.org/api/health")).toBeInTheDocument();
    expect(screen.queryByText("No live requests made")).not.toBeInTheDocument();
    expect(screen.getByText(/Actual requests made:/i).parentElement).toHaveTextContent("Actual requests made: 2");
    expect(screen.getByText(/Live evidence:/i).parentElement).toHaveTextContent("Live evidence: 3");
    expect(screen.getByText("https://app.example.org/openapi.json")).toBeInTheDocument();
    expect(screen.getByText("200 OK")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getByText("Not found")).toBeInTheDocument();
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

  it("renders full admin approval review details with copyable plan hash and hides approval buttons from analyst", async () => {
    const pendingLiveRun: AssessmentRunDetailRead = {
      ...RUN_DETAIL,
      id: "run-live-pending",
      status: "pending_approval",
      revision: 2,
      submitted_by: "analyst-submitter-1",
      authorization_id: "auth-live-001",
      scope_policy_id: "policy-live-001",
      scope_policy_version: 4,
      execution_mode: "authorized_live",
      adapter_id: "authorized.live-http.v1",
      target_hostname: "example.org",
      selected_modules: UNIVERSAL_ASSESSMENT_MODULES.map((m) => m.id),
      plan_hash: "d".repeat(64),
    };
    const events: PaginatedRunEventsResponse = {
      items: [
        {
          id: "evt-1",
          run_id: pendingLiveRun.id,
          sequence_no: 1,
          event_type: "run.created",
          previous_status: null,
          new_status: "draft",
          actor_id: "analyst-submitter-1",
          correlation_id: "corr-1",
          payload: {},
          created_at: "2026-12-15T08:56:00Z",
        },
        {
          id: "evt-2",
          run_id: pendingLiveRun.id,
          sequence_no: 2,
          event_type: "run.submitted",
          previous_status: "draft",
          new_status: "pending_approval",
          actor_id: "analyst-submitter-1",
          correlation_id: "corr-1",
          payload: {},
          created_at: "2026-12-15T08:57:00Z",
        },
      ],
      total: 2,
      limit: 25,
      offset: 0,
    };

    vi.spyOn(apiClient, "getAssessmentRun").mockResolvedValue(pendingLiveRun);
    vi.spyOn(apiClient, "listAssessmentRunEvents").mockResolvedValue(events);
    vi.spyOn(apiClient, "getRunDispatchStatus").mockRejectedValue(new ApiClientError("Not found", 404));

    const adminRender = await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "admin",
      routePath: "/runs/:runId",
      initialEntries: [`/runs/${pendingLiveRun.id}`],
    });

    expect(await screen.findByText("Approval Review Summary")).toBeInTheDocument();
    expect(screen.getByText("Authorization")).toBeInTheDocument();
    expect(screen.getByText("Scope")).toBeInTheDocument();
    expect(screen.getByText("Execution Configuration")).toBeInTheDocument();
    expect(screen.getAllByText("auth-live-001").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("policy-live-001").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("v4").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("analyst-submitter-1").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(pendingLiveRun.plan_hash).length).toBeGreaterThanOrEqual(1);
    for (const mod of UNIVERSAL_ASSESSMENT_MODULES) {
      expect(screen.getByText(`${mod.label} (${mod.id})`)).toBeInTheDocument();
    }
    expect(screen.getByText("run.submitted")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve run" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject run" })).toBeInTheDocument();

    const user = userEvent.setup();
    const writeTextSpy = vi
      .spyOn(navigator.clipboard, "writeText")
      .mockResolvedValue(undefined);
    await user.click(screen.getByRole("button", { name: /copy plan hash/i }));
    expect(writeTextSpy).toHaveBeenCalledWith(pendingLiveRun.plan_hash);
    expect(await screen.findByText("Copied")).toBeInTheDocument();
    adminRender.unmount();

    await renderWithAuth(<AssessmentRunDetailPage />, {
      role: "analyst",
      routePath: "/runs/:runId",
      initialEntries: [`/runs/${pendingLiveRun.id}`],
    });
    expect(await screen.findByText("Approval Review Summary")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve run" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reject run" })).not.toBeInTheDocument();
  });
});
