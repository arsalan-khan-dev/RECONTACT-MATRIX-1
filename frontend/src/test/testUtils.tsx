import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { vi } from "vitest";
import { AuthProvider } from "../features/auth/AuthContext";
import { setStoredToken } from "../lib/apiClient";
import type { User, UserRole } from "../types/api";

const ORIGINAL_FETCH = globalThis.fetch;

export function makeMockUser(role: UserRole = "admin"): User {
  return {
    id: `user-${role}-1`,
    email: `${role}@recontact.dev`,
    full_name: `${role.toUpperCase()} Operator`,
    role,
    is_active: true,
    last_login_at: null,
    created_at: "2026-12-01T10:00:00Z",
  };
}

export async function renderWithAuth(
  ui: ReactNode,
  {
    role = "admin",
    initialEntries = ["/"],
    routePath = "/",
  }: {
    role?: UserRole;
    initialEntries?: string[];
    routePath?: string;
  } = {},
) {
  setStoredToken("mock-jwt-token");
  const user = makeMockUser(role);

  const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input instanceof Request ? input.url : String(input);
    if (url.endsWith("/auth/me")) {
      return new Response(JSON.stringify(user), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return ORIGINAL_FETCH(input, init);
  });

  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const result = render(
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <MemoryRouter initialEntries={initialEntries}>
          <Routes>
            <Route path={routePath} element={ui} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );

  await waitFor(() => {
    expect(fetchSpy).toHaveBeenCalled();
  });

  return { ...result, fetchSpy, user };
}
