import { useEffect, useState } from "react";
import { apiClient } from "../services/api";
import type { CrawlCandidatesSummary, Project } from "../types/api";

export function HighValuePage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [candidates, setCandidates] = useState<CrawlCandidatesSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const res = await apiClient.listProjects(1, 50);
        setProjects(res.items);
        if (res.items.length > 0) {
          setSelectedProjectId(res.items[0].id);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Không thể tải danh sách project.");
      }
    })();
  }, []);

  useEffect(() => {
    if (!selectedProjectId) return;
    void (async () => {
      try {
        setCandidates(await apiClient.getCrawlCandidates(selectedProjectId));
      } catch (err) {
        setError(err instanceof Error ? err.message : "Không thể tải crawl candidates.");
      }
    })();
  }, [selectedProjectId]);

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <div className="flex items-center gap-3">
          <h1 className="text-[24px] font-bold text-navy">High-value Links & Selective Crawl</h1>
          <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-brandAmber border border-brandAmber/20">
            Phase 4 · Final Scoring BLOCKED
          </span>
        </div>
        <p className="text-slate-600 mt-1">
          Auto Spam được loại khỏi hàng đợi crawl. Final Quality Scoring chỉ kích hoạt khi đủ 6 rubric trong
          `12_DECISIONS_REQUIRED.md`.
        </p>
      </div>

      <div className="bg-white border border-borderSoft rounded-xl p-4 flex items-center gap-4">
        <label className="text-xs font-semibold text-slate-700">Project:</label>
        <select
          value={selectedProjectId}
          onChange={(e) => setSelectedProjectId(e.target.value)}
          className="px-3 py-2 border border-borderSoft rounded-lg text-sm bg-white"
        >
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} ({p.normalized_domain})
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div className="bg-red-50 border border-brandRed/30 text-brandRed px-4 py-3 rounded-lg text-sm">
          {error}
        </div>
      )}

      {candidates && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="bg-white border border-borderSoft rounded-xl p-4">
            <div className="text-xs text-slate-500">Ứng viên hợp lệ (sample)</div>
            <div className="text-xl font-bold text-navy mt-1">{candidates.eligible_count}</div>
          </div>
          <div className="bg-white border border-borderSoft rounded-xl p-4">
            <div className="text-xs text-slate-500">Auto Spam đã skip crawl</div>
            <div className="text-xl font-bold text-brandGreen mt-1">{candidates.auto_spam_skipped_count}</div>
          </div>
          <div className="bg-white border border-borderSoft rounded-xl p-4">
            <div className="text-xs text-slate-500">Trạng thái Final Quality Rubric</div>
            <div className="text-xs font-mono font-semibold text-brandAmber mt-2">
              {candidates.quality_rubric_status}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
