import type { ApiErrorPayload, HealthResponse, TokenResponse, User } from "../types/api";
import type {
  AuditOutcome,
  PaginatedAuditLogsResponse,
  PaginatedTargetsResponse,
  ScopeDecisionRead,
  ScopeEvaluationPayload,
  ScopePolicyCreatePayload,
  ScopePolicyRead,
  ScopePolicyReviewPayload,
  ScopePolicyUpdatePayload,
  TargetCreatePayload,
  TargetDetailRead,
  TargetRead,
  TargetStatus,
  TargetType,
  TargetUpdatePayload,
} from "../types/governance";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000/api/v1";

const TOKEN_STORAGE_KEY = "recontact_access_token";

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
  }
}

export function getStoredToken(): string | null {
  return sessionStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

function buildQuery(params: Record<string, string | number | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== null && val !== "") {
      search.set(key, String(val));
    }
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");

  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    let code = "http_error";
    try {
      const data = (await response.json()) as ApiErrorPayload;
      if (data.error?.message) {
        message = data.error.message;
        code = data.error.code;
      }
    } catch {
      // Preserve fallback HTTP message if response is non-JSON.
    }
    throw new ApiClientError(message, response.status, code);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getHealth: () => request<HealthResponse>("/health"),
  login: (email: string, password: string) =>
    request<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  registerDev: (email: string, full_name: string, password: string) =>
    request<User>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, full_name, password }),
    }),
  getMe: () => request<User>("/auth/me"),
  listUsers: () => request<User[]>("/users"),

  // Targets
  listTargets: (params: {
    status?: TargetStatus;
    target_type?: TargetType;
    search?: string;
    limit?: number;
    offset?: number;
  } = {}) => request<PaginatedTargetsResponse>(`/targets${buildQuery(params)}`),

  getTarget: (targetId: string) => request<TargetDetailRead>(`/targets/${targetId}`),

  createTarget: (payload: TargetCreatePayload) =>
    request<TargetRead>("/targets", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateTarget: (targetId: string, payload: TargetUpdatePayload) =>
    request<TargetRead>(`/targets/${targetId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  activateTarget: (targetId: string, note?: string) =>
    request<TargetRead>(`/targets/${targetId}/activate`, {
      method: "POST",
      body: JSON.stringify(note ? { note } : {}),
    }),

  deactivateTarget: (targetId: string, note?: string) =>
    request<TargetRead>(`/targets/${targetId}/deactivate`, {
      method: "POST",
      body: JSON.stringify(note ? { note } : {}),
    }),

  archiveTarget: (targetId: string, note?: string) =>
    request<TargetRead>(`/targets/${targetId}/archive`, {
      method: "POST",
      body: JSON.stringify(note ? { note } : {}),
    }),

  // Scope Policies
  listScopePolicies: (targetId: string) =>
    request<ScopePolicyRead[]>(`/targets/${targetId}/scope-policies`),

  createScopePolicy: (targetId: string, payload: ScopePolicyCreatePayload) =>
    request<ScopePolicyRead>(`/targets/${targetId}/scope-policies`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateScopePolicy: (policyId: string, payload: ScopePolicyUpdatePayload) =>
    request<ScopePolicyRead>(`/scope-policies/${policyId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  reviewScopePolicy: (policyId: string, payload: ScopePolicyReviewPayload) =>
    request<ScopePolicyRead>(`/scope-policies/${policyId}/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  revokeScopePolicy: (policyId: string, reason: string) =>
    request<ScopePolicyRead>(`/scope-policies/${policyId}/revoke`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  disableScopePolicy: (policyId: string, reason?: string) =>
    request<ScopePolicyRead>(`/scope-policies/${policyId}/disable`, {
      method: "POST",
      body: JSON.stringify(reason ? { reason } : {}),
    }),

  // Scope Governance Simulation (Zero Network I/O)
  evaluateSimulatedScope: (targetId: string, payload: ScopeEvaluationPayload) =>
    request<ScopeDecisionRead>(`/targets/${targetId}/scope-evaluate`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Audit Logs (Read-Only)
  listAuditLogs: (params: {
    event_type?: string;
    resource_type?: string;
    outcome?: AuditOutcome;
    actor_id?: string;
    limit?: number;
    offset?: number;
  } = {}) => request<PaginatedAuditLogsResponse>(`/audit-logs${buildQuery(params)}`),
};
