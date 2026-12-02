export interface ProjectContext {
  id: string;
  project_id: string;
  industry?: string | null;
  products_services?: string | null;
  target_markets?: string[] | null;
  core_topics?: string[] | null;
  brand_terms?: string[] | null;
  partner_domains?: string[] | null;
  priority_pages?: string[] | null;
  existing_disavow_confirmed: boolean;
}

export interface Project {
  id: string;
  name: string;
  target_domain: string;
  normalized_domain: string;
  status: string;
  created_at: string;
  updated_at: string;
  context?: ProjectContext | null;
}

export interface PaginatedProjects {
  items: Project[];
  total: number;
  page: number;
  page_size: number;
}

export interface RuleConfigSummary {
  name: string;
  version: string;
  production_enabled: boolean;
  sha256: string;
  payload: Record<string, unknown>;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  database_ok: boolean;
  configs_loaded: number;
  production_rules_enabled: boolean;
  r2_enabled?: boolean;
}

export interface ImportRecordOut {
  id: string;
  project_id: string;
  source_type: string;
  filename: string;
  file_sha256?: string | null;
  status: string;
  row_count?: number | null;
  validation_report?: Record<string, unknown> | null;
  confirmed_at?: string | null;
  created_at: string;
}

export interface ImportConfirmResponse {
  import_record: ImportRecordOut;
  snapshot: {
    id: string;
    label: string;
    scope: string;
    captured_at: string;
  };
  data_quality_report: Record<string, unknown>;
}

export interface SpamDryRunSummary {
  project_id: string;
  is_dry_run: boolean;
  production_enabled: boolean;
  total_backlinks_evaluated: number;
  auto_spam_count: number;
  protected_conflict_count: number;
  no_match_count: number;
  auto_spam_unique_urls: number;
  auto_spam_unique_domains: number;
  lost_auto_spam_count: number;
  rule_counts: Record<string, number>;
  crawl_skipped_for_auto_spam: boolean;
  ai_skipped_for_auto_spam: boolean;
}

export interface WhitelistEntryOut {
  id: string;
  project_id: string;
  entry_type: string;
  value: string;
  normalized_value: string;
  reason?: string | null;
  added_by: string;
  created_at: string;
}

export interface CrawlCandidatesSummary {
  project_id: string;
  eligible_count: number;
  auto_spam_skipped_count: number;
  quality_rubric_status: string;
  sample_candidates: string[];
}

export interface DecisionOut {
  id: string;
  project_id: string;
  backlink_id: string;
  primary_action: string;
  secondary_actions?: string[] | null;
  risk_status: string;
  quality_status: string;
  evidence_status: string;
  link_status: string;
  protection_status: string;
  reason?: string | null;
  updated_at: string;
}

export interface BacklinkListItem {
  id: string;
  project_id: string;
  normalized_source_url: string;
  normalized_target_url: string;
  source_domain: string;
  target_domain: string;
  is_self_link: boolean;
  anchor_text?: string | null;
  page_as?: number | null;
  external_links?: number | null;
  internal_links?: number | null;
  is_nofollow?: boolean | null;
  is_lost?: boolean | null;
  matched_rules?: string[];
  matched_signatures?: string[];
  decision?: DecisionOut | null;
}

export interface PaginatedBacklinks {
  items: BacklinkListItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface RecoveryOpportunityOut {
  id: string;
  project_id: string;
  backlink_id: string;
  recovery_type: string;
  priority_tier: string;
  rp_score?: number | null;
  verification_status: string;
  reason?: string | null;
  created_at: string;
}

export interface OverviewSummary {
  project_id: string;
  raw_observations: number;
  unique_backlinks: number;
  unique_source_domains: number;
  referring_domains_imported: number;
  auto_spam_count: number;
  manual_review_count: number;
  recovery_opportunities: number;
  whitelist_count: number;
  pending_imports_count?: number;
  rule_counts?: Record<string, number>;
}

export interface ExportRecordOut {
  id: string;
  project_id: string;
  export_type: string;
  file_path: string;
  status: string;
  metadata_payload?: Record<string, unknown> | null;
  created_at: string;
}
