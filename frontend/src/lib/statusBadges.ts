import type { BadgeTone } from "../components/ui/Badge";
import type {
  AuditOutcome,
  ScopeAuthorizationStatus,
  ScopePolicyStatus,
  TargetStatus,
} from "../types/governance";
import type {
  AssessmentStatus,
  FindingSeverity,
  FindingStatus,
  RiskPriority,
} from "../types/phase3";
import type { AssessmentRunStatus, RunDispatchStatus } from "../types/runs";

export function assessmentStatusTone(status: AssessmentStatus): BadgeTone {
  switch (status) {
    case "draft":
      return "neutral";
    case "pending_approval":
      return "warning";
    case "approved":
    case "completed":
      return "success";
    case "in_progress":
      return "info";
    case "cancelled":
      return "critical";
  }
}

export function assessmentRunStatusTone(status: AssessmentRunStatus): BadgeTone {
  switch (status) {
    case "draft":
    case "cancelled":
      return "neutral";
    case "pending_approval":
    case "pause_requested":
    case "paused":
    case "cancelling":
    case "expired":
      return "warning";
    case "approved":
    case "completed":
      return "success";
    case "queued":
    case "dispatching":
    case "running":
    case "resume_requested":
      return "info";
    case "failed":
    case "rejected":
      return "critical";
  }
}

export function runDispatchStatusTone(status: RunDispatchStatus): BadgeTone {
  switch (status) {
    case "pending":
      return "info";
    case "retry_wait":
    case "blocked":
      return "warning";
    case "delivered":
      return "success";
    case "failed":
      return "critical";
  }
}

export function findingStatusTone(status: FindingStatus): BadgeTone {
  switch (status) {
    case "open":
      return "critical";
    case "triaged":
      return "warning";
    case "remediated":
      return "success";
    case "false_positive":
      return "neutral";
    case "accepted_risk":
      return "planned";
  }
}

export function findingSeverityTone(severity: FindingSeverity): BadgeTone {
  switch (severity) {
    case "critical":
    case "high":
      return "critical";
    case "medium":
      return "warning";
    case "low":
      return "info";
    case "info":
      return "neutral";
  }
}

export function riskPriorityTone(priority: RiskPriority): BadgeTone {
  switch (priority) {
    case "p1":
      return "critical";
    case "p2":
      return "warning";
    case "p3":
      return "info";
    case "p4":
      return "neutral";
  }
}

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
