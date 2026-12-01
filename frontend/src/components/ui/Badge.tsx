import type { ReactNode } from "react";

export type BadgeTone = "neutral" | "info" | "success" | "warning" | "critical" | "planned";

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "border-border bg-surface text-text-secondary",
  info: "border-status-low/30 bg-status-low/10 text-status-low",
  success: "border-status-success/30 bg-status-success/10 text-status-success",
  warning: "border-status-medium/30 bg-status-medium/10 text-status-medium",
  critical: "border-status-critical/30 bg-status-critical/10 text-status-critical",
  planned: "border-status-advisory/30 bg-status-advisory/10 text-status-advisory",
};

interface BadgeProps {
  tone?: BadgeTone;
  children: ReactNode;
  className?: string;
}

export function Badge({ tone = "neutral", children, className = "" }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}
