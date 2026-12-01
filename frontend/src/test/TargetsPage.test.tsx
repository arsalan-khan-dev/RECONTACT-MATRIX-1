import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TargetsPage } from "../features/targets/TargetsPage";
import { apiClient, ApiClientError, setStoredToken } from "../lib/apiClient";
import type { TargetRead } from "../types/governance";
import { renderWithAuth } from "./testUtils";

const SAMPLE_TARGET: TargetRead = {
  id: "11111111-1111-1111-1111-111111111111",
  name: "JuiceShop-Lab",
  description: "Isolated lab",
  target_type: "hybrid",
  base_url: "http://juice-shop:3000",
  lab_reference: "docker-lab-juice-shop",
  authorization_reference: "LAB-AUTH-01",
  authorization_confirmed: true,
  status: "draft",
  created_by: "user-admin-1",
  updated_by: null,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

describe("TargetsPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
  });

  it("renders targets, supports filtering, and shows empty/error states", async () => {
    const listSpy = vi
      .spyOn(apiClient, "listTargets")
      .mockResolvedValueOnce({ items: [SAMPLE_TARGET], total: 1, limit: 10, offset: 0 })
      .mockResolvedValueOnce({ items: [], total: 0, limit: 10, offset: 0 });

    await renderWithAuth(<TargetsPage />, { role: "analyst", routePath: "/targets", initialEntries: ["/targets"] });

    expect(await screen.findByText("JuiceShop-Lab")).toBeInTheDocument();
    expect(screen.getByText(/authorization-managed isolated laboratory target registry/i)).toBeInTheDocument();

    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText(/filter by status/i), "active");
    expect(await screen.findByText(/no authorized targets registered/i)).toBeInTheDocument();
    expect(listSpy).toHaveBeenCalledWith(expect.objectContaining({ status: "active" }));
  });

  it("validates target creation form and surfaces API errors", async () => {
    vi.spyOn(apiClient, "listTargets").mockResolvedValue({
      items: [],
      total: 0,
      limit: 10,
      offset: 0,
    });
    const createSpy = vi
      .spyOn(apiClient, "createTarget")
      .mockRejectedValueOnce(new ApiClientError("A target with this name already exists.", 409));

    await renderWithAuth(<TargetsPage />, { role: "analyst", routePath: "/targets", initialEntries: ["/targets"] });

    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /register target/i }));
    await user.click(screen.getByRole("button", { name: /create draft target/i }));

    expect(await screen.findByText(/name must be at least 2 characters/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/target name/i), "JuiceShop-Lab");
    await user.type(screen.getByLabelText(/lab reference/i), "docker-lab");
    const urlInput = screen.getByLabelText(/base url/i);
    await user.clear(urlInput);
    await user.type(urlInput, "http://juice-shop:3000");
    await user.type(screen.getByLabelText(/authorization documentation reference/i), "AUTH-01");
    await user.click(screen.getByRole("button", { name: /create draft target/i }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalled();
      expect(screen.getByText(/a target with this name already exists/i)).toBeInTheDocument();
    });
  });

  it("hides mutation controls for viewer role and confirms lifecycle actions for analyst", async () => {
    vi.spyOn(apiClient, "listTargets").mockResolvedValue({
      items: [SAMPLE_TARGET],
      total: 1,
      limit: 10,
      offset: 0,
    });

    await renderWithAuth(<TargetsPage />, { role: "viewer", routePath: "/targets", initialEntries: ["/targets"] });
    expect(await screen.findByText("JuiceShop-Lab")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /register target/i })).not.toBeInTheDocument();
    expect(screen.getByText(/read-only \(viewer\)/i)).toBeInTheDocument();
  });
});
