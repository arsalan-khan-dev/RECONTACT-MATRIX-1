import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TargetDetailPage } from "../features/targets/TargetDetailPage";
import { apiClient, setStoredToken } from "../lib/apiClient";
import type { ScopePolicyRead, TargetDetailRead } from "../types/governance";
import { renderWithAuth } from "./testUtils";

const TARGET_DETAIL: TargetDetailRead = {
  id: "11111111-1111-1111-1111-111111111111",
  name: "JuiceShop-Lab",
  description: "Isolated lab",
  target_type: "hybrid",
  base_url: "http://juice-shop:3000",
  lab_reference: "docker-lab-juice-shop",
  authorization_reference: "LAB-AUTH-01",
  authorization_confirmed: true,
  status: "active",
  created_by: "user-admin-1",
  updated_by: null,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
  active_scope_policy: null,
};

const DRAFT_POLICY: ScopePolicyRead = {
  id: "22222222-2222-2222-2222-222222222222",
  target_id: TARGET_DETAIL.id,
  version: 1,
  allowed_lab_identifiers: ["juice-shop:3000"],
  allowed_hostnames: ["app.example.org"],
  allowed_path_prefixes: ["/rest"],
  excluded_paths: ["/rest/user/reset-password"],
  max_requests_per_sec: 2,
  scan_intensity: "conservative",
  authorization_status: "pending_review",
  policy_status: "draft",
  expires_at: "2026-12-10T10:00:00Z",
  created_by: "user-analyst-1",
  reviewed_by: null,
  reviewed_at: null,
  review_note: null,
  revoked_by: null,
  revoked_at: null,
  revocation_reason: null,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

describe("TargetDetailPage, Scope Policies & Simulator", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
  });

  it("shows admin approval controls for admin and restricts approval for analyst", async () => {
    vi.spyOn(apiClient, "getTarget").mockResolvedValue(TARGET_DETAIL);
    vi.spyOn(apiClient, "listScopePolicies").mockResolvedValue([DRAFT_POLICY]);

    const { unmount } = await renderWithAuth(<TargetDetailPage />, {
      role: "admin",
      routePath: "/targets/:id",
      initialEntries: [`/targets/${TARGET_DETAIL.id}`],
    });

    expect(await screen.findByText("JuiceShop-Lab")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /approve & activate/i })).toBeInTheDocument();
    unmount();

    await renderWithAuth(<TargetDetailPage />, {
      role: "analyst",
      routePath: "/targets/:id",
      initialEntries: [`/targets/${TARGET_DETAIL.id}`],
    });

    expect(await screen.findByText(/admin approval required/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /approve & activate/i })).not.toBeInTheDocument();
  });

  it("prevents editing revoked policies and runs Scope Governance Simulator", async () => {
    const revokedPolicy: ScopePolicyRead = {
      ...DRAFT_POLICY,
      authorization_status: "revoked",
      policy_status: "disabled",
      revocation_reason: "Expired lab window",
    };

    vi.spyOn(apiClient, "getTarget").mockResolvedValue(TARGET_DETAIL);
    vi.spyOn(apiClient, "listScopePolicies").mockResolvedValue([revokedPolicy]);
    const evalSpy = vi.spyOn(apiClient, "evaluateSimulatedScope").mockResolvedValue({
      is_simulation: true,
      allowed: false,
      reason_code: "DENY_POLICY_REVOKED",
      message: "Scope policy authorization has been revoked.",
      target_id: TARGET_DETAIL.id,
      policy_id: revokedPolicy.id,
      policy_version: 1,
      matched_rule: null,
      normalized_host: "juice-shop:3000",
      normalized_path: "/rest/products",
      evaluated_at: "2026-12-01T12:00:00Z",
    });

    await renderWithAuth(<TargetDetailPage />, {
      role: "analyst",
      routePath: "/targets/:id",
      initialEntries: [`/targets/${TARGET_DETAIL.id}`],
    });

    expect(await screen.findByText(/revoked: expired lab window/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /edit draft/i })).not.toBeInTheDocument();
    expect(screen.getByText(/simulation only — no network requests/i)).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /run simulated policy check/i }));

    await waitFor(() => {
      expect(evalSpy).toHaveBeenCalled();
      expect(screen.getByTestId("simulation-result")).toHaveTextContent("SIMULATED: DENIED");
      expect(screen.getByTestId("simulation-result")).toHaveTextContent("DENY_POLICY_REVOKED");
    });
  });

  it("submits exact allowed hostnames with a new policy draft", async () => {
    vi.spyOn(apiClient, "getTarget").mockResolvedValue(TARGET_DETAIL);
    vi.spyOn(apiClient, "listScopePolicies").mockResolvedValue([]);
    const createSpy = vi.spyOn(apiClient, "createScopePolicy").mockResolvedValue(DRAFT_POLICY);

    await renderWithAuth(<TargetDetailPage />, {
      role: "analyst",
      routePath: "/targets/:id",
      initialEntries: [`/targets/${TARGET_DETAIL.id}`],
    });

    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /new policy draft/i }));
    await user.type(screen.getByLabelText(/allowed hostnames/i), "app.example.org, api.example.org");
    await user.click(screen.getByRole("button", { name: /create draft version/i }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith(
        TARGET_DETAIL.id,
        expect.objectContaining({
          allowed_hostnames: ["app.example.org", "api.example.org"],
        }),
      );
    });
  });
});
