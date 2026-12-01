import type {
  CrawlCandidatesSummary,
  ExportRecordOut,
  HealthResponse,
  ImportConfirmResponse,
  ImportRecordOut,
  OverviewSummary,
  PaginatedBacklinks,
  PaginatedProjects,
  Project,
  RecoveryOpportunityOut,
  RuleConfigSummary,
  SpamDryRunSummary,
  WhitelistEntryOut,
} from "../types/api";

const API_BASE =
  import.meta.env.VITE_API_BASE_URL ??
  (import.meta.env.PROD ? "/api/v1" : "http://localhost:8000/api/v1");

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export const apiClient = {
  getHealth: () => requestJson<HealthResponse>("/health"),
  listProjects: (page = 1, pageSize = 20) =>
    requestJson<PaginatedProjects>(`/projects?page=${page}&page_size=${pageSize}`),
  createProject: (payload: {
    name: string;
    target_domain: string;
    context?: { industry?: string; partner_domains?: string[] };
  }) =>
    requestJson<Project>("/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listRules: () => requestJson<RuleConfigSummary[]>("/rules"),
  listImports: (projectId: string) =>
    requestJson<ImportRecordOut[]>(`/imports?project_id=${encodeURIComponent(projectId)}`),
  uploadImport: async (projectId: string, sourceType: string, file: File): Promise<ImportRecordOut> => {
    const form = new FormData();
    form.append("project_id", projectId);
    form.append("source_type", sourceType);
    form.append("file", file);
    const res = await fetch(`${API_BASE}/imports`, { method: "POST", body: form });
    if (!res.ok) {
      throw new Error((await res.text()) || `HTTP ${res.status}`);
    }
    return (await res.json()) as ImportRecordOut;
  },
  confirmImport: (importId: string, snapshotLabel?: string) =>
    requestJson<ImportConfirmResponse>(`/imports/${importId}/confirm`, {
      method: "POST",
      body: JSON.stringify({ snapshot_label: snapshotLabel }),
    }),
  batchConfirmImports: (projectId: string, importIds: string[], snapshotLabel?: string) =>
    requestJson<{ snapshot: { id: string; label: string }; confirmed_count: number; reports: Record<string, unknown>[] }>(
      "/imports/batch-confirm",
      {
        method: "POST",
        body: JSON.stringify({ project_id: projectId, import_ids: importIds, snapshot_label: snapshotLabel }),
      },
    ),
  ingestCsvChunk: (payload: {
    project_id: string;
    snapshot_id?: string;
    snapshot_label?: string;
    source_type: string;
    filename: string;
    csv_chunk_text: string;
    is_final_chunk: boolean;
    import_id?: string;
  }) =>
    requestJson<{
      import_id: string;
      snapshot_id: string;
      row_count_so_far: number;
      is_final_chunk: boolean;
      chunk_report: Record<string, unknown>;
    }>("/imports/ingest-chunk", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  runAllDryRun: (projectId: string) =>
    requestJson<Record<string, unknown>>(`/audits/run-all-dry-run?project_id=${encodeURIComponent(projectId)}`, {
      method: "POST",
    }),
  runSpamDryRun: (projectId: string) =>
    requestJson<SpamDryRunSummary>(`/audits/spam-dry-run?project_id=${encodeURIComponent(projectId)}`, {
      method: "POST",
    }),
  listWhitelist: (projectId: string) =>
    requestJson<WhitelistEntryOut[]>(`/whitelist?project_id=${encodeURIComponent(projectId)}`),
  addWhitelist: (payload: { project_id: string; entry_type: string; value: string; reason?: string }) =>
    requestJson<WhitelistEntryOut>("/whitelist", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getCrawlCandidates: (projectId: string) =>
    requestJson<CrawlCandidatesSummary>(`/audits/crawl-candidates?project_id=${encodeURIComponent(projectId)}`),
  runDecisionDryRun: (projectId: string) =>
    requestJson<Record<string, unknown>>(`/audits/decision-dry-run?project_id=${encodeURIComponent(projectId)}`, {
      method: "POST",
    }),
  listBacklinks: (projectId: string, primaryAction?: string, page = 1, pageSize = 20, search?: string) => {
    const qs = new URLSearchParams({ project_id: projectId, page: String(page), page_size: String(pageSize) });
    if (primaryAction) qs.set("primary_action", primaryAction);
    if (search && search.trim()) qs.set("search", search.trim());
    return requestJson<PaginatedBacklinks>(`/backlinks?${qs.toString()}`);
  },
  overrideBacklink: (backlinkId: string, projectId: string, payload: { actor: string; reason: string; after_action: string }) =>
    requestJson<Record<string, unknown>>(`/backlinks/${backlinkId}/override?project_id=${encodeURIComponent(projectId)}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listRecovery: (projectId: string) =>
    requestJson<RecoveryOpportunityOut[]>(`/recovery?project_id=${encodeURIComponent(projectId)}`),
  getOverview: (projectId: string) =>
    requestJson<OverviewSummary>(`/overview?project_id=${encodeURIComponent(projectId)}`),
  listExports: (projectId: string) =>
    requestJson<ExportRecordOut[]>(`/exports?project_id=${encodeURIComponent(projectId)}`),
  createExport: (payload: { project_id: string; export_type: string; existing_disavow_text?: string }) =>
    requestJson<ExportRecordOut>("/exports", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getExportDownloadUrl: (exportId: string) => `${API_BASE}/exports/${exportId}/download`,
};
