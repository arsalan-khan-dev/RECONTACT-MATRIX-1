import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AssessmentHistoryDetailPage, AssessmentHistoryPage } from "../features/history/AssessmentHistoryPages";
import { ReportDetailPage } from "../features/reports/ReportsPages";
import { ApiClientError, apiClient } from "../lib/apiClient";
import type { ReportRead } from "../types/phase5";

function renderRoutes(initialEntry: string) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/assessment-history" element={<AssessmentHistoryPage />} />
          <Route path="/assessment-history/:id" element={<AssessmentHistoryDetailPage />} />
          <Route path="/reports/:id" element={<ReportDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const report: ReportRead = {
  id: "report-1",
  assessment_id: "assessment-1",
  snapshot_id: "snapshot-1",
  report_type: "technical",
  format: "pdf",
  template_version: "1",
  status: "completed",
  canonical_payload_hash: "hash",
  created_by: "user-1",
  created_at: "2026-12-01T10:00:00Z",
  completed_at: "2026-12-01T10:00:00Z",
  expires_at: null,
};

describe("Phase 5 navigation and recovery states", () => {
  afterEach(() => vi.restoreAllMocks());

  it("navigates to assessment history details without a document reload and retries a failed snapshot query", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "listAssessmentHistory").mockResolvedValue({
      items: [{
        id: "assessment-1",
        name: "Lab assessment",
        assessment_type: "web",
        status: "completed",
        target_id: "target-1",
        target_name: "Lab",
        created_at: "2026-12-01T10:00:00Z",
        started_at: null,
        completed_at: "2026-12-01T10:00:00Z",
        cancelled_at: null,
        snapshot_count: 1,
      }],
      total: 1,
      limit: 50,
      offset: 0,
    });
    vi.spyOn(apiClient, "getAssessmentHistory").mockResolvedValue({
      assessment: { name: "Lab assessment" },
      timeline: [],
    });
    const snapshots = vi.spyOn(apiClient, "listAssessmentSnapshots")
      .mockRejectedValueOnce(new ApiClientError("Snapshots are temporarily unavailable.", 503))
      .mockResolvedValueOnce([]);

    renderRoutes("/assessment-history");
    await user.click(await screen.findByRole("link", { name: "Lab assessment" }));

    expect(await screen.findByRole("heading", { name: "Lab assessment" })).toBeInTheDocument();
    expect(await screen.findByText("Snapshots are temporarily unavailable.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /retry/i }));
    expect(await screen.findAllByText("No snapshots")).toHaveLength(2);
    expect(snapshots).toHaveBeenCalledTimes(2);
  });

  it("shows expired report download errors and allows retry", async () => {
    vi.spyOn(apiClient, "getReport").mockResolvedValue(report);
    const download = vi.spyOn(apiClient, "downloadReport")
      .mockRejectedValue(new ApiClientError("Report artifact has expired.", 410, "report_expired"));
    renderRoutes("/reports/report-1");

    fireEvent.click(await screen.findByRole("button", { name: "Download report" }));
    expect(await screen.findByText("Report artifact has expired.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /retry/i }));
    expect(await screen.findAllByText("Report artifact has expired.")).toHaveLength(1);
    expect(download).toHaveBeenCalledTimes(2);
  });
});
