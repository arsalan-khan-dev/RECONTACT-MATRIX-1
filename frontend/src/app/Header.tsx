import { LogOut, Menu } from "lucide-react";
import { useLocation } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { useAuth } from "../features/auth/AuthContext";
import { getNavigationItemForPath } from "./navigation";

interface HeaderProps {
  onOpenMobileMenu: () => void;
}

export function Header({ onOpenMobileMenu }: HeaderProps) {
  const auth = useAuth();
  const { user, logout } = auth;
  const workspaces = auth.workspaces ?? [];
  const activeWorkspace = auth.activeWorkspace ?? null;
  const switchWorkspace = auth.switchWorkspace ?? (() => undefined);
  const workspaceNotice = auth.workspaceNotice ?? null;
  const clearWorkspaceNotice = auth.clearWorkspaceNotice ?? (() => undefined);
  const location = useLocation();

  const currentNav = getNavigationItemForPath(location.pathname);

  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-surface px-4 lg:px-6">
      <div className="flex items-center gap-3">
        {workspaceNotice && (
          <button
            type="button"
            onClick={clearWorkspaceNotice}
            className="hidden rounded border border-status-medium/40 px-2 py-1 text-[11px] text-status-medium lg:block"
            title="Dismiss workspace membership notice"
          >
            {workspaceNotice}
          </button>
        )}
        {workspaces.length > 0 && (
          <label className="hidden items-center gap-2 text-xs text-text-secondary md:flex">
            <span>Workspace</span>
            <select
              aria-label="Active workspace"
              value={activeWorkspace?.id ?? ""}
              onChange={(event) => switchWorkspace(event.target.value)}
              className="h-8 rounded-md border border-border bg-surface px-2 text-xs text-text-primary"
            >
              {workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="rounded p-1.5 text-text-secondary hover:bg-card hover:text-text-primary lg:hidden"
        >
          <Menu className="h-5 w-5" />
        </button>
        <div className="flex items-center gap-2 text-xs text-text-secondary">
          <span className="hidden sm:inline">{currentNav.group}</span>
          <span className="hidden text-text-muted sm:inline">/</span>
          <span className="font-semibold text-text-primary">{currentNav.label}</span>
        </div>
      </div>

      <div className="flex items-center gap-3">
        {user && (
          <div className="flex items-center gap-2.5">
            <div className="hidden text-right sm:block">
              <p className="text-xs font-medium text-text-primary">{user.full_name}</p>
              <p className="font-mono text-[11px] text-text-muted">{user.email}</p>
            </div>
            <Badge tone="info" className="uppercase">
              {user.role}
            </Badge>
            <Button variant="ghost" size="sm" onClick={logout} aria-label="Sign out">
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Sign Out</span>
            </Button>
          </div>
        )}
      </div>
    </header>
  );
}
