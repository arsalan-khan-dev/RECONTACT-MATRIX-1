import type { AssessmentType, FindingRead, FindingSeverity, RiskPriority } from "./phase3";

export interface SyntheticFindingFixture {
  fixture_id: string;
  title: string;
  category: string;
  severity: FindingSeverity;
  risk_priority: RiskPriority;
  risk_score: number | null;
  affected_component: string;
  description: string;
  remediation_guidance: string;
  origin: "synthetic_fixture";
}

export interface SyntheticAssessmentProfile {
  profile_id: string;
  name: string;
  description: string;
  version: string;
  compatible_assessment_types: AssessmentType[];
  execution_mode: "fixture_only";
  fixtures: SyntheticFindingFixture[];
}

export interface SyntheticProfileCatalogRead {
  catalog_version: string;
  profiles: SyntheticAssessmentProfile[];
}

export interface SyntheticProfileApplyPayload {
  profile_id: string;
  fixture_ids?: string[];
}

export interface SyntheticProfileApplyRead {
  assessment_id: string;
  profile_id: string;
  profile_version: string;
  fixture_count: number;
  created_count: number;
  findings: FindingRead[];
}
