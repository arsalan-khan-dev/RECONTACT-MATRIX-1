import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "../app/AppShell";

const { mockUseAuth } = vi.hoisted(() => ({ mockUseAuth: vi.fn() }));

vi.mock("../features/auth/AuthContext", () => ({
  useAuth: mockUseAuth,
}));

vi.mock("../app/Header", () => ({
  Header: () => null,
}));

vi.mock("../app/Sidebar", () => ({
  Sidebar: () => null,
}));

function renderWorkspaceRoute(initialPath: string, auth: Record<string, unknown>) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  mockUseAuth.mockReturnValue(auth);

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route element={<AppShell />}>
            <Route path="/dashboard" element={<div>Dashboard data</div>} />
            <Route path="/settings" element={<div>Workspace settings</div>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("workspace onboarding gate", () => {
  afterEach(() => {
    mockUseAuth.mockReset();
  });

  it("directs authenticated users without workspaces to settings instead of loading scoped pages", () => {
    renderWorkspaceRoute("/dashboard", {
      user: { id: "admin-id", role: "admin" },
      workspaces: [],
      workspacesLoading: false,
    });

    expect(screen.getByRole("heading", { name: "Workspace setup required" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open workspace settings" })).toHaveAttribute(
      "href",
      "/settings",
    );
    expect(screen.queryByText("Dashboard data")).not.toBeInTheDocument();
  });

  it("keeps workspace settings accessible when no workspace exists", () => {
    renderWorkspaceRoute("/settings", {
      user: { id: "admin-id", role: "admin" },
      workspaces: [],
      activeWorkspace: null,
      workspacesLoading: false,
    });

    expect(screen.getByText("Workspace settings")).toBeInTheDocument();
  });

  it("does not render workspace pages until an available workspace is selected", () => {
    renderWorkspaceRoute("/dashboard", {
      user: { id: "admin-id", role: "admin" },
      workspaces: [{ id: "workspace-id", name: "Available workspace" }],
      activeWorkspace: null,
      workspacesLoading: false,
    });

    expect(screen.getByRole("heading", { name: "Workspace setup required" })).toBeInTheDocument();
    expect(screen.queryByText("Dashboard data")).not.toBeInTheDocument();
  });

  it("waits for membership resolution before rendering workspace-scoped pages", () => {
    renderWorkspaceRoute("/dashboard", {
      user: { id: "admin-id", role: "admin" },
      workspaces: [],
      workspacesLoading: true,
    });

    expect(screen.getByRole("status")).toHaveTextContent("Loading workspace access...");
    expect(screen.queryByText("Dashboard data")).not.toBeInTheDocument();
  });
});
