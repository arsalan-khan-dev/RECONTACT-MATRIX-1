export type AuthorizationDecision = "approve" | "reject";
export type OwnershipVerificationStatus = "pending" | "verified" | "rejected";
export type AuthorizationEvidenceType =
  | "authorization_letter"
  | "domain_control"
  | "contract"
  | "local_fixture_consent";
export type FindingConfidence = "tentative" | "firm" | "confirmed";
export type FindingOrigin = "synthetic_fixture" | "authorized_import";
export type ReviewDecision = "approve" | "reject";
export type ReviewRecommendation =
  | "manual_review"
  | "consider_remediation"
  | "collect_synthetic_evidence";

export interface AuthorizationCreatePayload {
  authorization_reference: string;
  evidence_reference?: string;
  authorized_hostnames: string[];
  evidence_metadata: {
    type: AuthorizationEvidenceType;
    sha256?: string;
  };
  authorized_party: string;
  purpose: string;
  valid_from: string;
  valid_until: string;
}

export interface AuthorizationRead {
  id: string;
  authorization_reference?: string;
  evidence_reference?: string | null;
  authorized_hostnames: string[];
  evidence_metadata: {
    type: AuthorizationEvidenceType;
    sha256?: string | null;
  } | null;
  ownership_verification_status: OwnershipVerificationStatus;
  authorized_party?: string;
  purpose?: string;
  valid_from?: string;
  valid_until?: string;
  status?: string;
  review_note?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  created_by?: string;
  created_at?: string;
  updated_at?: string;
}

export interface AuthorizationReviewPayload {
  decision: AuthorizationDecision;
  review_note: string;
  ownership_verification: Exclude<OwnershipVerificationStatus, "pending">;
}

export interface AuthorizationRevokePayload {
  reason: string;
}

export interface FindingImportRecord {
  source_record_id: string;
  title: string;
  category: string;
  severity: string;
  affected_component: string;
  description: string;
  remediation_guidance: string;
  cvss_vector?: string;
  confidence: FindingConfidence;
  confidence_basis: string;
  evidence?: EvidenceImportRecord[];
}

export interface EvidenceImportRecord {
  evidence_reference: string;
  evidence_type: "synthetic_observation" | "configuration_note" | "header_snapshot" | "schema_reference";
  description: string;
  generate_integrity_hash?: boolean;
}

export interface FindingImportPayload {
  assessment_id: string;
  origin: FindingOrigin;
  source_name: string;
  authorization_id?: string;
  records: FindingImportRecord[];
}

export interface FindingImportBatchRead {
  id: string;
  assessment_id?: string;
  total_records?: number;
  created_count?: number;
  linked_count?: number;
  status?: string;
  origin?: FindingOrigin;
  source_name?: string;
  records_imported?: number;
}

export interface FindingSourceRead {
  id?: string;
  source_record_id?: string;
  source_name?: string;
  origin?: FindingOrigin | string;
  authorization_id?: string | null;
  [key: string]: unknown;
}

export interface FindingScoreRead {
  id?: string;
  cvss_version?: string;
  cvss_score?: number | string;
  cvss_severity?: string;
  vector?: string;
  confidence?: FindingConfidence;
  confidence_basis?: string;
  score?: number | string | null;
  created_at?: string;
}

export interface FindingScorePayload {
  vector: string;
  confidence: FindingConfidence;
  confidence_basis: string;
}

export interface IntelligenceRunRead {
  id: string;
  provider?: string;
  status?: string;
  summary?: string;
  result?: unknown;
  [key: string]: unknown;
}

export interface GeminiAssessmentSummaryRead {
  provider: "google-gemini";
  status: "completed";
  is_advisory: boolean;
  assessment_id: string;
  finding_count: number;
  summary: string;
  explanation: string;
  suggested_remediation: string;
  severity_explanation: string;
  assessment_summary: string;
  source_records: Record<string, unknown>;
  explanation_notice: string;
}

export interface ReviewItemRead {
  id: string;
  finding_id?: string;
  intelligence_run_id?: string | null;
  recommendation_type?: ReviewRecommendation;
  summary?: string;
  status?: string;
  decision?: ReviewDecision | null;
  rationale?: string | null;
  [key: string]: unknown;
}

export interface PaginatedReviewItemsRead {
  items: ReviewItemRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface ReviewItemCreatePayload {
  recommendation_type: ReviewRecommendation;
  summary: string;
  intelligence_run_id?: string;
}

export interface ReviewItemDecisionPayload {
  decision: ReviewDecision;
  rationale: string;
}
