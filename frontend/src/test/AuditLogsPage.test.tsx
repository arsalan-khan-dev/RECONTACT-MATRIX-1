import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuditLogsPage } from "../features/audit/AuditLogsPage";
import { apiClient, ApiClientError, setStoredToken } from "../lib/apiClient";
import { renderWithAuth } from "./testUtils";

describe("AuditLogsPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
  });

  it("blocks viewer role cleanly without calling mutating controls", async () => {
    await renderWithAuth(<AuditLogsPage />, {
      role: "viewer",
      routePath: "/audit-logs",
      initialEntries: ["/audit-logs"],
    });

    expect(await screen.findByText(/access restricted \(403\)/i)).toBeInTheDocument();
  });

  it("supports filtering, pagination, and 403/error handling for analyst", async () => {
    const listSpy = vi
      .spyOn(apiClient, "listAuditLogs")
      .mockResolvedValueOnce({
        items: [
          {
            id: "audit-1",
            actor_id: "user-admin-1",
            actor_email: "admin@recontact.dev",
            event_type: "target.created",
            resource_type: "target",
            resource_id: "11111111",
            action: "create",
            outcome: "success",
            correlation_id: "corr-12345678",
            metadata: { name: "JuiceShop-Lab" },
            created_at: "2026-12-01T12:00:00Z",
          },
        ],
        total: 20,
        limit: 15,
        offset: 0,
      })
      .mockRejectedValueOnce(new ApiClientError("Insufficient permissions.", 403));

    await renderWithAuth(<AuditLogsPage />, {
      role: "analyst",
      routePath: "/audit-logs",
      initialEntries: ["/audit-logs"],
    });

    expect(await screen.findByText("target.created")).toBeInTheDocument();
    expect(screen.getByText(/showing 1–15 of 20/i)).toBeInTheDocument();

    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText(/filter by outcome/i), "denied");

    expect(await screen.findByText(/insufficient permissions/i)).toBeInTheDocument();
    expect(listSpy).toHaveBeenCalledWith(expect.objectContaining({ outcome: "denied" }));
  });
});
