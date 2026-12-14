import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import {
  apiClient,
  getActiveWorkspaceId,
  getStoredToken,
  setActiveWorkspaceId,
  setStoredToken,
} from "../../lib/apiClient";
import type { User, WorkspaceRead } from "../../types/api";

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  registerDev: (email: string, fullName: string, password: string) => Promise<void>;
  logout: () => void;
  authConfig: { devRegistrationEnabled: boolean; initialAdminRequired: boolean } | null;
  workspaces: WorkspaceRead[];
  activeWorkspace: WorkspaceRead | null;
  activeWorkspaceRole: "admin" | "analyst" | "viewer" | null;
  workspacesLoading: boolean;
  switchWorkspace: (workspaceId: string) => void;
  refreshWorkspaces: (preferredWorkspaceId?: string) => Promise<void>;
  workspaceNotice: string | null;
  clearWorkspaceNotice: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(() => Boolean(getStoredToken()));
  const [authConfig, setAuthConfig] = useState<{
    devRegistrationEnabled: boolean;
    initialAdminRequired: boolean;
  } | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceRead[]>([]);
  const [activeWorkspace, setActiveWorkspace] = useState<WorkspaceRead | null>(null);
  const [workspacesLoading, setWorkspacesLoading] = useState<boolean>(() =>
    Boolean(getStoredToken()),
  );
  const activeWorkspaceRole = activeWorkspace?.membership_role ?? null;
  const [workspaceNotice, setWorkspaceNotice] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .getAuthConfig()
      .then((config) =>
        setAuthConfig({
          devRegistrationEnabled: config.dev_registration_enabled,
          initialAdminRequired: config.initial_admin_required,
        }),
      )
      .catch(() => setAuthConfig(null));
  }, []);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setIsLoading(false);
      return;
    }

    let cancelled = false;
    apiClient
      .getMe()
      .then((me) => {
        if (!cancelled) setUser(me);
      })
      .catch(() => {
        if (!cancelled) {
          setStoredToken(null);
          setUser(null);
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const refreshWorkspaces = useCallback(async (preferredWorkspaceId?: string) => {
    if (!getStoredToken()) {
      setWorkspaces([]);
      setActiveWorkspace(null);
      setActiveWorkspaceId(null);
      setWorkspacesLoading(false);
      return;
    }
    setWorkspacesLoading(true);
    try {
      const items = await apiClient.listWorkspaces();
      setWorkspaces(items);
      const stored = getActiveWorkspaceId();
      const selected =
        items.find((item) => item.id === preferredWorkspaceId) ??
        items.find((item) => item.id === stored) ??
        items[0] ??
        null;
      setActiveWorkspace(selected);
      setActiveWorkspaceId(selected?.id ?? null);
      setWorkspaceNotice(null);
      if (selected && selected.id !== stored) {
        window.dispatchEvent(
          new CustomEvent("recontact-workspace-changed", {
            detail: { workspaceId: selected.id },
          }),
        );
      }
    } catch {
      setWorkspaces([]);
      setWorkspaceNotice("Your active workspace membership was revoked or is unavailable.");
      setActiveWorkspace(null);
      setActiveWorkspaceId(null);
    } finally {
      setWorkspacesLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user) {
      void refreshWorkspaces();
    }
  }, [user, refreshWorkspaces]);

  const switchWorkspace = useCallback((workspaceId: string) => {
    const selected = workspaces.find((item) => item.id === workspaceId);
    if (!selected) {
      setActiveWorkspaceId(null);
      setActiveWorkspace(null);
      return;
    }
    setActiveWorkspaceId(selected.id);
    setActiveWorkspace(selected);
    window.dispatchEvent(
      new CustomEvent("recontact-workspace-changed", {
        detail: { workspaceId: selected.id },
      }),
    );
  }, [workspaces]);

  const login = useCallback(async (email: string, password: string) => {
    const result = await apiClient.login(email, password);
    setStoredToken(result.access_token);
    setWorkspacesLoading(true);
    setUser(result.user);
  }, []);

  const registerDev = useCallback(
    async (email: string, fullName: string, password: string) => {
      await apiClient.registerDev(email, fullName, password);
      await login(email, password);
    },
    [login],
  );

  const logout = useCallback(() => {
    setStoredToken(null);
    setActiveWorkspaceId(null);
    setWorkspacesLoading(false);
    setActiveWorkspace(null);
    setWorkspaces([]);
    setUser(null);
    window.dispatchEvent(new Event("recontact-workspace-cleared"));
  }, []);
  const clearWorkspaceNotice = useCallback(() => setWorkspaceNotice(null), []);

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        login,
        registerDev,
        logout,
        authConfig,
        workspaces,
        activeWorkspace,
        activeWorkspaceRole,
        workspacesLoading,
        switchWorkspace,
        refreshWorkspaces,
        workspaceNotice,
        clearWorkspaceNotice,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return ctx;
}
