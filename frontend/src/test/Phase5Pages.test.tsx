import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach } from "vitest";
import { AssessmentComparisonPage } from "../features/comparison/AssessmentComparisonPage";
import { AssessmentHistoryPage } from "../features/history/AssessmentHistoryPages";
import { ReportsPage } from "../features/reports/ReportsPages";
import { AssetsPage, ReconnaissancePage } from "../features/surface/SurfacePages";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "../features/auth/AuthContext";
import { vi } from "vitest";
import { apiClient, setStoredToken } from "../lib/apiClient";
import { renderWithAuth } from "./testUtils";

describe("Phase 5 page boundaries", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
  });

  it("uses distinct labels for reconnaissance and asset inventory navigation", async () => {
    vi.spyOn(apiClient, "listTargets").mockResolvedValue({
      items: [],
      total: 0,
      limit: 100,
      offset: 0,
    });

    const assets = await renderWithAuth(<AssetsPage />, {
      role: "analyst",
      routePath: "/assets",
      initialEntries: ["/assets"],
    });
    expect(await screen.findByRole("heading", { name: "Assets & Endpoints" })).toBeInTheDocument();
    assets.unmount();

    await renderWithAuth(<ReconnaissancePage />, {
      role: "analyst",
      routePath: "/reconnaissance",
      initialEntries: ["/reconnaissance"],
    });
    expect(await screen.findByRole("heading", { name: "Reconnaissance" })).toBeInTheDocument();
  });

  it("renders assessment history with an empty state", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={["/assessment-history"]}>
          <Routes>
            <Route path="/assessment-history" element={<AssessmentHistoryPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("Assessment History")).toBeInTheDocument();
  });

  it("renders comparison route controls", () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={["/assessments/compare"]}>
          <Routes>
            <Route path="/assessments/compare" element={<AssessmentComparisonPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(screen.getByText("Assessment Comparison")).toBeInTheDocument();
  });

  it("renders reports route controls", () => {
    setStoredToken("mock-token");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : String(input);
      if (url.endsWith("/auth/me")) {
        return new Response(JSON.stringify({
          id: "admin-1",
          email: "admin@recontact.dev",
          full_name: "Admin",
          role: "admin",
          is_active: true,
          last_login_at: null,
          created_at: "2026-12-01T00:00:00Z",
        }), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url.includes("/reports")) {
        return new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={["/reports"]}>
            <Routes>
              <Route path="/reports" element={<ReportsPage />} />
            </Routes>
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>,
    );
    expect(screen.getByText("Security Reports")).toBeInTheDocument();
  });
});
