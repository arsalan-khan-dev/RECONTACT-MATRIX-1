export type UserRole = "admin" | "analyst" | "viewer";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface HealthResponse {
  status: "healthy" | "degraded";
  service: string;
  version: string;
  environment: string;
  checks: {
    database: "ok" | "unavailable";
    redis: "ok" | "unavailable";
    report_storage?: "ok" | "unavailable";
  };
}

export interface ApiErrorPayload {
  error?: {
    code: string;
    message: string;
    details?: unknown;
  };
}

export interface AuthConfigRead {
  dev_registration_enabled: boolean;
  initial_admin_required: boolean;
}

export interface WorkspaceRead {
  id: string;
  name: string;
  slug: string;
  status: "active" | "archived";
  created_by: string;
  created_at: string;
  updated_at: string;
  membership_role?: "admin" | "analyst" | "viewer" | null;
}

export interface WorkspaceCreatePayload {
  name: string;
  slug: string;
}

export interface TargetCredentialStatusRead {
  configured: boolean;
  auth_type: "basic" | "bearer" | "api_key" | null;
  updated_at: string | null;
}

export interface TargetCredentialWritePayload {
  auth_type: "basic" | "bearer" | "api_key";
  username?: string | null;
  secret: string;
  header_name?: string | null;
}
