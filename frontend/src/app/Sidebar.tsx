import { PanelLeftClose, PanelLeftOpen, Shield } from "lucide-react";
import { NavLink, useLocation } from "react-router-dom";
import { getNavigationItemForPath, NAVIGATION_ITEMS, type NavItem } from "./navigation";

interface SidebarProps {
  collapsed: boolean;
  mobileOpen: boolean;
  onToggleCollapse: () => void;
  onCloseMobile: () => void;
}

const GROUPS: NavItem["group"][] = [
  "Overview",
  "Operations",
  "Surface & Testing",
  "Intelligence & Output",
  "Governance",
];

export function Sidebar({
  collapsed,
  mobileOpen,
  onToggleCollapse,
  onCloseMobile,
}: SidebarProps) {
  const location = useLocation();
  const currentNav = getNavigationItemForPath(location.pathname);

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/60 lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside
        aria-label="Primary navigation"
        className={`fixed inset-y-0 left-0 z-40 flex flex-col border-r border-border bg-surface transition-all duration-150 lg:static ${
          collapsed ? "lg:w-16" : "lg:w-60"
        } ${mobileOpen ? "w-60 translate-x-0" : "-translate-x-full lg:translate-x-0"}`}
      >
        <div className="flex h-14 items-center justify-between border-b border-border px-3.5">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded border border-border bg-card text-brand">
              <Shield className="h-4 w-4" aria-hidden="true" />
            </div>
            {!collapsed && (
              <span className="truncate text-sm font-semibold tracking-tight text-text-primary">
                ReconTact Matrix
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden rounded p-1 text-text-muted hover:bg-card hover:text-text-primary lg:inline-flex"
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-2.5 py-4">
          {GROUPS.map((group) => {
            const items = NAVIGATION_ITEMS.filter((item) => item.group === group);
            return (
              <div key={group} className="space-y-1">
                {!collapsed && (
                  <p className="px-2.5 text-[11px] font-medium uppercase tracking-wider text-text-muted">
                    {group}
                  </p>
                )}
                {items.map((item) => {
                  const Icon = item.icon;
                  const isAncestorOfCurrent =
                    currentNav.path !== item.path &&
                    currentNav.path.startsWith(`${item.path}/`);
                  const isExactCurrentRoute =
                    currentNav.path === item.path && location.pathname === item.path;
                  return (
                    <NavLink
                      key={item.path}
                      to={item.path}
                      end={item.path === "/" || isAncestorOfCurrent || isExactCurrentRoute}
                      onClick={onCloseMobile}
                      title={collapsed ? item.label : undefined}
                      className={({ isActive }) =>
                        `flex items-center justify-between rounded-md px-2.5 py-2 text-xs font-medium transition-colors ${
                          isActive
                            ? "bg-brand/15 text-text-primary"
                            : "text-text-secondary hover:bg-card hover:text-text-primary"
                        }`
                      }
                    >
                      <span className="flex items-center gap-2.5 truncate">
                        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                        {!collapsed && <span className="truncate">{item.label}</span>}
                      </span>
                      {!collapsed && !item.implemented && (
                        <span className="rounded border border-border px-1.5 py-0.5 font-mono text-[10px] text-text-muted">
                          {item.phase.replace("Phase ", "P")}
                        </span>
                      )}
                    </NavLink>
                  );
                })}
              </div>
            );
          })}
        </nav>

        {!collapsed && (
          <div className="border-t border-border px-3.5 py-2.5 font-mono text-[11px] text-text-muted">
            Operator workspace
          </div>
        )}
      </aside>
    </>
  );
}
