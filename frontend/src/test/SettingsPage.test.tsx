import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SettingsPage } from "../features/settings/SettingsPage";
import { apiClient } from "../lib/apiClient";

const { mockUseAuth } = vi.hoisted(() => ({ mockUseAuth: vi.fn() }));

vi.mock("../features/auth/AuthContext", () => ({
  useAuth: mockUseAuth,
}));

const WORKSPACE = {
  id: "workspace-1",
  name: "Lab workspace",
  slug: "lab-workspace",
  status: "active" as const,
  created_by: "user-admin",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
  membership_role: "admin" as const,
};

function renderSettings() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <SettingsPage />
    </QueryClientProvider>,
  );
}

describe("Settings workspace management", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    mockUseAuth.mockReset();
  });

  it("allows a global administrator to create the first workspace and selects it", async () => {
    const user = userEvent.setup();
    const refreshWorkspaces = vi.fn().mockResolvedValue(undefined);
    mockUseAuth.mockReturnValue({
      user: { id: "user-admin", role: "admin", email: "admin@example.test" },
      workspaces: [],
      activeWorkspace: null,
      activeWorkspaceRole: null,
      refreshWorkspaces,
    });
    vi.spyOn(apiClient, "getAuthConfig").mockResolvedValue({
      dev_registration_enabled: false,
      initial_admin_required: false,
    });
    const createWorkspace = vi.spyOn(apiClient, "createWorkspace").mockResolvedValue(WORKSPACE);

    renderSettings();
    await user.type(screen.getByLabelText("Workspace name"), "Lab workspace");
    await user.type(screen.getByLabelText("Slug"), "lab-workspace");
    await user.click(screen.getByRole("button", { name: "Create workspace" }));

    expect(createWorkspace).toHaveBeenCalledWith({ name: "Lab workspace", slug: "lab-workspace" });
    expect(await screen.findByRole("status")).toHaveTextContent("Workspace created.");
    await waitFor(() => expect(refreshWorkspaces).toHaveBeenCalledWith(WORKSPACE.id));
  });

  it("validates workspace slugs before submitting", async () => {
    const user = userEvent.setup();
    mockUseAuth.mockReturnValue({
      user: { id: "user-admin", role: "admin" },
      workspaces: [],
      activeWorkspace: null,
      activeWorkspaceRole: null,
      refreshWorkspaces: vi.fn(),
    });
    vi.spyOn(apiClient, "getAuthConfig").mockResolvedValue({
      dev_registration_enabled: false,
      initial_admin_required: false,
    });
    const createWorkspace = vi.spyOn(apiClient, "createWorkspace");

    renderSettings();
    await user.type(screen.getByLabelText("Workspace name"), "Lab workspace");
    fireEvent.change(screen.getByLabelText("Slug"), { target: { value: "invalid slug" } });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Use lowercase letters, numbers, and single hyphens.",
    );
    expect(screen.getByRole("button", { name: "Create workspace" })).toBeDisabled();
    expect(createWorkspace).not.toHaveBeenCalled();
  });

  it("uses the active workspace role for membership permissions", async () => {
    mockUseAuth.mockReturnValue({
      user: { id: "user-admin", role: "admin" },
      workspaces: [WORKSPACE],
      activeWorkspace: WORKSPACE,
      activeWorkspaceRole: "analyst",
      refreshWorkspaces: vi.fn(),
    });
    vi.spyOn(apiClient, "getAuthConfig").mockResolvedValue({
      dev_registration_enabled: false,
      initial_admin_required: false,
    });
    vi.spyOn(apiClient, "listWorkspaceMemberships").mockResolvedValue([]);

    renderSettings();

    expect(await screen.findByText("No membership records are available.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Set membership" })).not.toBeInTheDocument();
  });
});
