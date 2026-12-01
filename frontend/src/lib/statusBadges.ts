import type { BadgeTone } from "../components/ui/Badge";
import type {
  AuditOutcome,
  ScopeAuthorizationStatus,
  ScopePolicyStatus,
  TargetStatus,
} from "../types/governance";

export function targetStatusTone(status: TargetStatus): BadgeTone {
  switch (status) {
    case "active":
      return "success";
    case "draft":
      return "info";
    case "inactive":
      return "warning";
    case "archived":
      return "neutral";
  }
}

export function policyAuthStatusTone(status: ScopeAuthorizationStatus): BadgeTone {
  switch (status) {
    case "approved":
      return "success";
    case "pending_review":
      return "warning";
    case "revoked":
      return "critical";
    case "expired":
      return "neutral";
  }
}

export function policyStatusTone(status: ScopePolicyStatus): BadgeTone {
  switch (status) {
    case "active":
      return "success";
    case "draft":
      return "info";
    case "disabled":
      return "neutral";
  }
}

export function auditOutcomeTone(outcome: AuditOutcome): BadgeTone {
  switch (outcome) {
    case "success":
      return "success";
    case "denied":
      return "warning";
    case "failure":
      return "critical";
  }
}
