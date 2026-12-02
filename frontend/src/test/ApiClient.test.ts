import { afterEach, describe, expect, it, vi } from "vitest";
import { apiClient, setStoredToken } from "../lib/apiClient";

describe("Phase 3 API client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setStoredToken(null);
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
});
