import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { NAVIGATION_ITEMS } from "../app/navigation";
import { DataTable } from "../components/ui/DataTable";
import { AuthProvider } from "../features/auth/AuthContext";
import { DashboardPage } from "../features/dashboard/DashboardPage";
import { ModulePlaceholderPage } from "../features/placeholders/ModulePlaceholderPage";

describe("Reusable UI Components & Views", () => {
  it("renders DataTable loading, empty, and error states cleanly", () => {
    const cols = [{ key: "name", header: "Name", render: (r: { name: string }) => r.name }];

    const { rerender } = render(
      <DataTable columns={cols} rows={[]} rowKey={(r) => r.name} isLoading />,
    );
    expect(screen.getByRole("status", { name: /loading table/i })).toBeInTheDocument();

    rerender(
      <DataTable
        columns={cols}
        rows={[]}
        rowKey={(r) => r.name}
        emptyTitle="No targets yet"
        emptyDescription="Add an authorized target."
      />,
    );
    expect(screen.getByText("No targets yet")).toBeInTheDocument();

    rerender(
      <DataTable columns={cols} rows={[]} rowKey={(r) => r.name} error="Backend unreachable" />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Backend unreachable");
  });

  it("marks unfinished modules honestly as scheduled placeholders", () => {
    const targetsNav = NAVIGATION_ITEMS.find((i) => i.path === "/targets")!;
    render(<ModulePlaceholderPage module={targetsNav} />);
    expect(screen.getByText(/scheduled for phase 2/i)).toBeInTheDocument();
    expect(screen.getByText(/module not yet implemented/i)).toBeInTheDocument();
  });

  it("renders DashboardPage with live health response", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          status: "healthy",
          service: "ReconTact Matrix",
          version: "0.1.0",
          environment: "test",
          checks: { database: "ok", redis: "ok" },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <DashboardPage />
        </AuthProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("healthy")).toBeInTheDocument();
    expect(screen.getByText(/architecture module readiness/i)).toBeInTheDocument();
    vi.restoreAllMocks();
  });
});
