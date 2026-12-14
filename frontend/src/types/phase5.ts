export type ReportFormat = "pdf" | "html" | "json" | "markdown";
export type ReportType = "technical" | "executive" | "remediation" | "full";

export interface DashboardFilters {
  date_from?: string;
  date_to?: string;
  target_id?: string;
  assessment_type?: string;
  assessment_status?: string;
  finding_status?: string;
  finding_severity?: string;
  origin?: string;
}

export interface DashboardSummaryRead {
  total_assessments: number;
  assessment_status_distribution: Record<string, number>;
  assessment_type_distribution: Record<string, number>;
  total_findings: number;
  finding_severity_distribution: Record<string, number>;
  finding_status_distribution: Record<string, number>;
  cvss_distribution: Record<string, number>;
  confidence_distribution: Record<string, number>;
  total_evidence: number;
  accepted_risk_count: number;
  remediation_progress: Record<string, number>;
}

export interface TrendPointRead {
  period: string;
  total_assessments: number;
  total_findings: number;
  remediated_findings: number;
}

export interface DashboardTrendsRead {
  granularity: "day" | "week" | "month";
  items: TrendPointRead[];
}

export interface RecentAssessmentRead {
  id: string;
  name: string;
  assessment_type: string;
  status: string;
  target_id: string;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface PaginatedRecentAssessments {
  items: RecentAssessmentRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface RecentFindingRead {
  id: string;
  assessment_id: string;
  title: string;
  category: string;
  severity: string;
  status: string;
  origin: string;
  execution_mode: "synthetic" | "controlled_local" | "authorized_architecture" | "authorized_config";
  cvss_score: number | null;
  confidence: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaginatedRecentFindings {
  items: RecentFindingRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface RemediationProgressRead {
  open: number;
  triaged: number;
  remediated: number;
  false_positive: number;
  accepted_risk: number;
  remediation_rate: number;
}

export interface AssessmentHistoryRead {
  id: string;
  name: string;
  assessment_type: string;
  status: string;
  target_id: string;
  target_name: string;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  snapshot_count: number;
}

export interface PaginatedAssessmentHistory {
  items: AssessmentHistoryRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface AssessmentSnapshotFindingRead {
  id: string;
  finding_id: string | null;
  fingerprint: string;
  title: string;
  category: string;
  affected_component: string;
  severity: string;
  status: string;
  risk_priority: string;
  risk_score: number | null;
  origin: string;
  execution_mode: "synthetic" | "controlled_local" | "authorized_architecture" | "authorized_config";
  cvss_vector: string | null;
  cvss_score: number | null;
  cvss_severity: string | null;
  cvss_version: string | null;
  confidence: string | null;
  confidence_basis: string | null;
  captured_at: string;
}

export interface AssessmentSnapshotRead {
  id: string;
  assessment_id: string;
  snapshot_version: number;
  captured_at: string;
  assessment_status: string;
  assessment_type: string;
  target_id: string;
  scope_policy_id: string;
  scope_policy_version: number;
  aggregate_payload: Record<string, unknown>;
  timeline_payload: Record<string, unknown>;
  source_hash: string;
  created_by: string;
  created_at: string;
  findings?: AssessmentSnapshotFindingRead[];
}

export interface AssessmentComparisonPayload {
  baseline_assessment_id: string;
  current_assessment_id: string;
  baseline_snapshot_id?: string | null;
  current_snapshot_id?: string | null;
  allow_cross_target?: boolean;
  persist?: boolean;
}

export interface AssessmentComparisonRead {
  id: string | null;
  baseline_assessment_id: string;
  current_assessment_id: string;
  baseline_snapshot_id: string;
  current_snapshot_id: string;
  result_payload: {
    summary: Record<string, number>;
    findings: Array<Record<string, unknown>>;
    limitations: string[];
  };
  result_hash: string;
  calculated_at: string;
}

export interface ReportCreatePayload {
  report_type: ReportType;
  format: ReportFormat;
  snapshot_id?: string | null;
}

export interface ReportRead {
  id: string;
  assessment_id: string;
  snapshot_id: string;
  report_type: ReportType;
  format: ReportFormat;
  template_version: string;
  status: "generating" | "completed" | "failed";
  canonical_payload_hash: string;
  created_by: string;
  created_at: string;
  completed_at: string | null;
  expires_at: string | null;
}

export interface PaginatedReports {
  items: ReportRead[];
  total: number;
  limit: number;
  offset: number;
}
