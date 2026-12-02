import { Lock } from "lucide-react";

export function PermissionDenied({ message }: { message: string }) {
  return (
    <div
      role="alert"
      className="flex items-start gap-3 rounded-lg border border-status-medium/40 bg-status-medium/10 p-4 text-sm text-text-secondary"
    >
      <Lock className="mt-0.5 h-5 w-5 shrink-0 text-status-medium" aria-hidden="true" />
      <div>
        <h2 className="font-semibold text-text-primary">Access Restricted (403)</h2>
        <p className="mt-0.5 text-xs">{message}</p>
      </div>
    </div>
  );
}
