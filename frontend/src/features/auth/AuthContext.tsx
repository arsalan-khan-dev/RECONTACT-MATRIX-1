import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { apiClient, getStoredToken, setStoredToken } from "../../lib/apiClient";
import type { User } from "../../types/api";

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  registerDev: (email: string, fullName: string, password: string) => Promise<void>;
  logout: () => void;
  authConfig: { devRegistrationEnabled: boolean; initialAdminRequired: boolean } | null;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(() => Boolean(getStoredToken()));
  const [authConfig, setAuthConfig] = useState<{
    devRegistrationEnabled: boolean;
    initialAdminRequired: boolean;
  } | null>(null);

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

  const login = useCallback(async (email: string, password: string) => {
    const result = await apiClient.login(email, password);
    setStoredToken(result.access_token);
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
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, isLoading, login, registerDev, logout, authConfig }}>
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
