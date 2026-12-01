import { Construction } from "lucide-react";
import { Badge } from "../../components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import type { NavItem } from "../../app/navigation";

interface ModulePlaceholderPageProps {
  module: NavItem;
}

export function ModulePlaceholderPage({ module }: ModulePlaceholderPageProps) {
  const Icon = module.icon;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <Icon className="h-5 w-5 text-brand" aria-hidden="true" />
          <h1 className="text-lg font-semibold text-text-primary">{module.label}</h1>
        </div>
        <Badge tone="planned">Scheduled for {module.phase}</Badge>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Construction className="h-4 w-4 text-status-advisory" aria-hidden="true" />
            Module Not Yet Implemented
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm text-text-secondary">
          <p>{module.summary}</p>
          <p className="text-xs text-text-muted">
            Per Phase 1 boundaries, scanner integrations, reconnaissance crawlers, AI analysis, and
            assessment workflows are intentionally excluded until their scheduled roadmap phase.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
