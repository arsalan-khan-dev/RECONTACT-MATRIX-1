import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Link, Outlet, useLocation } from "react-router-dom";
import { LoadingSpinner } from "../components/ui/States";
import { useAuth } from "../features/auth/AuthContext";
import { Header } from "./Header";
import { Sidebar } from "./Sidebar";

export function AppShell() {
  const queryClient = useQueryClient();
  const { pathname } = useLocation();
  const { user, activeWorkspace, workspacesLoading } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const settingsPage = pathname === "/settings";
  const workspaceLoading = Boolean(user) && workspacesLoading && !settingsPage;
  const workspaceRequired =
    Boolean(user) && !workspacesLoading && !activeWorkspace && !settingsPage;
  useEffect(() => {
    const invalidate = () => {
      void queryClient.invalidateQueries();
    };
    window.addEventListener("recontact-workspace-changed", invalidate);
    window.addEventListener("recontact-workspace-cleared", invalidate);
    return () => {
      window.removeEventListener("recontact-workspace-changed", invalidate);
      window.removeEventListener("recontact-workspace-cleared", invalidate);
    };
  }, [queryClient]);

  return (
    <div className="flex h-screen overflow-hidden bg-canvas text-text-primary">
      <Sidebar
        collapsed={collapsed}
        mobileOpen={mobileOpen}
        onToggleCollapse={() => setCollapsed((prev) => !prev)}
        onCloseMobile={() => setMobileOpen(false)}
      />
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <Header onOpenMobileMenu={() => setMobileOpen(true)} />
        <main className="flex-1 overflow-y-auto p-4 lg:p-6">
          <div className="mx-auto max-w-[1440px]">
            {workspaceLoading ? (
              <LoadingSpinner label="Loading workspace access..." />
            ) : workspaceRequired ? (
              <section
                role="status"
                className="mx-auto mt-10 max-w-2xl rounded-lg border border-border bg-surface p-6"
              >
                <h1 className="text-lg font-semibold text-text-primary">
                  Workspace setup required
                </h1>
                <p className="mt-2 text-sm text-text-secondary">
                  Select an active workspace or create one before opening workspace data. If none
                  are available, ask a workspace administrator to grant access.
                </p>
                <Link
                  to="/settings"
                  className="mt-4 inline-flex rounded-md bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand/90"
                >
                  Open workspace settings
                </Link>
              </section>
            ) : (
              <Outlet />
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
