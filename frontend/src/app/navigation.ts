import {
  Activity,
  CheckSquare,
  Crosshair,
  FileBarChart2,
  Globe,
  History,
  LayoutDashboard,
  Network,
  ScrollText,
  Server,
  Settings,
  ShieldAlert,
  Webhook,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  path: string;
  label: string;
  group: "Overview" | "Operations" | "Surface & Testing" | "Intelligence & Output" | "Governance";
  icon: LucideIcon;
  phase: string;
  implemented: boolean;
  summary: string;
}

export const NAVIGATION_ITEMS: NavItem[] = [
  {
    path: "/dashboard",
    label: "Dashboard",
    group: "Overview",
    icon: LayoutDashboard,
    phase: "Phase 1",
    implemented: true,
    summary: "Platform health, authenticated session status, and phase readiness.",
  },
  {
    path: "/targets",
    label: "Targets & Scope",
    group: "Operations",
    icon: Crosshair,
    phase: "Phase 2",
    implemented: true,
    summary: "Target onboarding, authorization attestation, scope policies, and simulation.",
  },
  {
    path: "/assessments",
    label: "Assessments",
    group: "Operations",
    icon: Activity,
    phase: "Phase 3",
    implemented: true,
    summary: "Assessment governance records, approval lifecycle, and pinned scope details.",
  },
  {
    path: "/runs",
    label: "Assessment Runs",
    group: "Operations",
    icon: Activity,
    phase: "Phase 5",
    implemented: true,
    summary: "Server-authoritative synthetic run lifecycle, approval, and dispatch status.",
  },
  {
    path: "/reconnaissance",
    label: "Reconnaissance",
    group: "Surface & Testing",
    icon: Globe,
    phase: "Synthetic MVP",
    implemented: true,
    summary: "Fixture-only asset inventory and provenance review with no network discovery.",
  },
  {
    path: "/assets",
    label: "Assets & Endpoints",
    group: "Surface & Testing",
    icon: Server,
    phase: "Synthetic MVP",
    implemented: true,
    summary: "Normalized synthetic host, page, service, and REST endpoint inventory.",
  },
  {
    path: "/web-assessment",
    label: "Web Assessment",
    group: "Surface & Testing",
    icon: Network,
    phase: "Synthetic MVP",
    implemented: true,
    summary: "Fixture-only web assessment profiles and synthetic findings.",
  },
  {
    path: "/api-assessment",
    label: "API Assessment",
    group: "Surface & Testing",
    icon: Webhook,
    phase: "Synthetic MVP",
    implemented: true,
    summary: "Bounded local OpenAPI, GraphQL, and WebSocket fixture inventory and static review.",
  },
  {
    path: "/findings",
    label: "Findings",
    group: "Intelligence & Output",
    icon: ShieldAlert,
    phase: "Phase 3",
    implemented: true,
    summary: "Synthetic findings, evidence metadata, remediation, and risk summaries.",
  },
  {
    path: "/intelligence",
    label: "Security Intelligence",
    group: "Intelligence & Output",
    icon: ShieldAlert,
    phase: "Phase 4",
    implemented: true,
    summary: "Import authorized structured findings, preserve provenance, and calculate CVSS.",
  },
  {
    path: "/reviews",
    label: "Finding Review Queue",
    group: "Intelligence & Output",
    icon: CheckSquare,
    phase: "Phase 4",
    implemented: true,
    summary: "Human review of advisory recommendations as records only.",
  },
  {
    path: "/reports",
    label: "Reports",
    group: "Intelligence & Output",
    icon: FileBarChart2,
    phase: "Phase 5",
    implemented: true,
    summary: "Technical, executive, API, and remediation report generation (HTML/PDF/JSON/MD).",
  },
  {
    path: "/assessment-history",
    label: "Assessment History",
    group: "Intelligence & Output",
    icon: History,
    phase: "Phase 5",
    implemented: true,
    summary: "Cross-run comparison tracking New, Persisting, and Resolved findings.",
  },
  {
    path: "/assessments/compare",
    label: "Assessment Comparison",
    group: "Intelligence & Output",
    icon: History,
    phase: "Phase 5",
    implemented: true,
    summary: "Compare two assessment snapshots and persisted finding changes.",
  },
  {
    path: "/audit-logs",
    label: "Audit Logs",
    group: "Governance",
    icon: ScrollText,
    phase: "Phase 2",
    implemented: true,
    summary: "Append-only governance log of authentication, target, scope, and RBAC events.",
  },
  {
    path: "/settings",
    label: "Settings",
    group: "Governance",
    icon: Settings,
    phase: "Synthetic MVP",
    implemented: true,
    summary: "Operator session, runtime configuration, and execution boundary status.",
  },
];

export function getNavigationItemForPath(pathname: string): NavItem {
  return NAVIGATION_ITEMS.reduce<NavItem | undefined>((match, item) => {
    const matches =
      item.path === pathname ||
      (item.path !== "/" && pathname.startsWith(`${item.path}/`));
    return matches && (!match || item.path.length > match.path.length) ? item : match;
  }, undefined) ?? NAVIGATION_ITEMS[0];
}
