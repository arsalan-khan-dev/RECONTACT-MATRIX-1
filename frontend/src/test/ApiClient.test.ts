import { afterEach, describe, expect, it, vi } from "vitest";
import { apiClient, setActiveWorkspaceId, setStoredToken } from "../lib/apiClient";

describe("Phase 3 API client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    setStoredToken(null);
    setActiveWorkspaceId(null);
  });

  it("accepts the evidence DELETE endpoint's empty 204 response", async () => {
    setStoredToken("synthetic-test-token");
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(null, { status: 204 }),
    );

    await expect(apiClient.deleteFindingEvidence("evidence-1")).resolves.toBeUndefined();
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining("/evidence/evidence-1"),
      expect.objectContaining({ method: "DELETE" }),
    );
  });

  it("includes authorization and active workspace headers for report downloads", async () => {
    const storage = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => storage.set(key, value),
      removeItem: (key: string) => storage.delete(key),
    });
    setStoredToken("synthetic-test-token");
    setActiveWorkspaceId("c3a682d8-9e59-45dc-a496-53b9ab673187");
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(new Uint8Array([37, 80, 68, 70]), {
        status: 200,
        headers: { "Content-Type": "application/pdf" },
      }),
    );

    const blob = await apiClient.downloadReport(
      "bed06938-1c79-4519-89bc-0e58cef33218",
      "pdf",
    );
    expect(blob.size).toBe(4);
    expect(blob.type).toBe("application/pdf");

    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining(
        "/reports/bed06938-1c79-4519-89bc-0e58cef33218/content/pdf",
      ),
      expect.objectContaining({
        headers: expect.any(Headers),
      }),
    );
    const [, options] = fetchSpy.mock.calls[0] as [string, RequestInit];
    const headers = options.headers as Headers;
    expect(headers.get("Authorization")).toBe("Bearer synthetic-test-token");
    expect(headers.get("X-Workspace-ID")).toBe(
      "c3a682d8-9e59-45dc-a496-53b9ab673187",
    );
  });
});
