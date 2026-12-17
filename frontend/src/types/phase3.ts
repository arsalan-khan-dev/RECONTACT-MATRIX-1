import type { ScopePolicySummary } from "./governance";

export type AssessmentType = "web" | "api" | "hybrid";
export type AssessmentStatus =
  | "draft"
  | "pending_approval"
  | "approved"
  | "in_progress"
  | "completed"
  | "cancelled";

export interface AssessmentRead {
  id: string;
  target_id: string;
  scope_policy_id: string;
  name: string;
  description: string | null;
  assessment_type: AssessmentType;
  status: AssessmentStatus;
  notes: string | null;
  approved_by: string | null;
  approved_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  created_by: string;
  updated_by: string | null;
  created_at: string;
  updated_at: string;
  submitted_by?: string | null;
  submitted_at?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  review_note?: string | null;
}

export interface AssessmentDetailRead extends AssessmentRead {
  target_name: string;
  pinned_scope_policy: ScopePolicySummary;
}

export interface PaginatedAssessmentsResponse {
  items: AssessmentRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface AssessmentSummaryRead {
  assessment_id: string;
  status: AssessmentStatus;
  total_findings: number;
  total_evidence: number;
  by_severity: Record<string, number>;
  by_status: Record<string, number>;
}

export interface AssessmentCreatePayload {
  target_id: string;
  name: string;
  description?: string | null;
  assessment_type: AssessmentType;
  notes?: string | null;
}

export interface AssessmentUpdatePayload {
  name?: string;
  description?: string | null;
  assessment_type?: AssessmentType;
  notes?: string | null;
}

export interface AssessmentReviewPayload {
  decision: "approve" | "reject";
  review_note: string;
  expected_updated_at?: string;
}

export interface AssessmentCancelPayload {
  reason?: string | null;
}

export type FindingSeverity = "critical" | "high" | "medium" | "low" | "info";
export type FindingStatus =
  | "open"
  | "triaged"
  | "remediated"
  | "false_positive"
  | "accepted_risk";
export type RiskPriority = "p1" | "p2" | "p3" | "p4";
export type EvidenceType =
  | "synthetic_observation"
  | "configuration_note"
  | "header_snapshot"
  | "schema_reference";
export type EvidenceProvenance =
  | "documentation_example"
  | "manual_simulation"
  | "synthetic_dataset"
  | "synthetic_fixture"
  | "test_harness";

export interface FindingRead {
  id: string;
  assessment_id: string;
  target_id: string;
  title: string;
  category: string;
  severity: FindingSeverity;
  status: FindingStatus;
  risk_priority: RiskPriority;
  risk_score: string | number | null;
  affected_component: string;
  description: string;
  remediation_guidance: string;
  risk_rationale: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  created_by: string;
  updated_by: string | null;
  created_at: string;
  updated_at: string;
  cvss_vector?: string | null;
  confidence?: "tentative" | "firm" | "confirmed" | null;
  confidence_basis?: string | null;
  origin?: "synthetic_fixture" | "authorized_import";
  execution_mode: "synthetic" | "controlled_local" | "authorized_architecture" | "authorized_config" | "authorized_live";
  source_profile_id?: string | null;
  source_fixture_id?: string | null;
  source_fixture_version?: string | null;
  check_id?: string | null;
  check_version?: string | null;
  affected_url?: string | null;
  observed_at?: string | null;
}

export interface FindingEvidenceRead {
  id: string;
  finding_id: string;
  evidence_reference: string;
  evidence_type: EvidenceType;
  description: string;
  provenance: string;
  origin?: "synthetic_fixture" | "authorized_import";
  execution_mode: "synthetic" | "controlled_local" | "authorized_architecture" | "authorized_config" | "authorized_live";
  check_id?: string | null;
  check_version?: string | null;
  affected_url?: string | null;
  observed_at?: string | null;
  integrity_hash: string | null;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface FindingDetailRead extends FindingRead {
  evidence_items: FindingEvidenceRead[];
}

export interface PaginatedFindingsResponse {
  items: FindingRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface RiskSummaryRead {
  target_id: string | null;
  assessment_id: string | null;
  total_findings: number;
  total_evidence: number;
  accepted_risk_count: number;
  by_severity: Record<string, number>;
  by_status: Record<string, number>;
  by_priority: Record<string, number>;
}

export interface FindingCreatePayload {
  title: string;
  category: string;
  severity: FindingSeverity;
  risk_priority: RiskPriority;
  risk_score: number | null;
  affected_component: string;
  description: string;
  remediation_guidance: string;
}

export type FindingUpdatePayload = Partial<FindingCreatePayload>;

export interface FindingStatusPayload {
  status: FindingStatus;
  risk_rationale?: string;
}

export interface EvidenceCreatePayload {
  evidence_reference: string;
  evidence_type: EvidenceType;
  description: string;
  provenance: EvidenceProvenance;
  generate_integrity_hash: boolean;
}

export type EvidenceUpdatePayload = Partial<
  Pick<FindingEvidenceRead, "evidence_type" | "description" | "provenance">
>;
