import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Play } from "lucide-react";
import { HelpTooltip } from "../components/HelpTooltip";
import { apiClient } from "../services/api";
import { useProject } from "../stores/ProjectContext";
import type { OverviewSummary } from "../types/api";

export function OverviewPage() {
  const { selectedProjectId, selectedProject } = useProject();
  const [overview, setOverview] = useState<OverviewSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [runningAudit, setRunningAudit] = useState(false);
  const [lastRun, setLastRun] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadOverview = useCallback(async () => {
    if (!selectedProjectId) {
      setOverview(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      setOverview(await apiClient.getOverview(selectedProjectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải KPI tổng quan.");
    } finally {
      setLoading(false);
    }
  }, [selectedProjectId]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  async function handleRunAllDryRun() {
    if (!selectedProjectId) return;
    setRunningAudit(true);
    setError(null);
    try {
      const res = await apiClient.runAllDryRun(selectedProjectId);
      setLastRun(res);
      await loadOverview();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Chạy Audit Dry-run thất bại.");
    } finally {
      setRunningAudit(false);
    }
  }

  return (
    <div className="space-y-6 max-w-6xl">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-[24px] font-bold text-navy">Overview & Audit Pipeline</h1>
          <p className="text-slate-600 mt-1">
            {selectedProject
              ? `Dự án: ${selectedProject.name} (${selectedProject.normalized_domain})`
              : "Chưa có project nào. Bấm 'Tạo Project' ở thanh bên trái."}
          </p>
        </div>

        <button
          type="button"
          disabled={runningAudit || !selectedProjectId || (overview?.unique_backlinks ?? 0) === 0}
          onClick={handleRunAllDryRun}
          className="inline-flex items-center gap-2 px-5 py-2.5 bg-brandBlue text-white text-sm font-semibold rounded-lg hover:bg-blue-700 disabled:opacity-50"
        >
          <Play className="w-4 h-4" />
          <span>{runningAudit ? "Đang chạy Full Audit Dry-run..." : "Chạy Full Audit Dry-run (1-Click)"}</span>
        </button>
      </div>

      {overview && (overview.pending_imports_count ?? 0) > 0 && (
        <div className="bg-amber-50 border border-brandAmber/30 rounded-xl p-4 flex items-center justify-between gap-4 text-sm">
          <span>
            Có <strong>{overview.pending_imports_count}</strong> file CSV đang chờ <strong>Confirm Snapshot</strong>.
            Hãy confirm trước khi chạy Audit.
          </span>
          <Link
            to="/data-sources"
            className="px-3 py-1.5 bg-brandAmber text-white text-xs font-semibold rounded-lg shrink-0"
          >
            Đi tới Data Sources
          </Link>
        </div>
      )}

      {overview && overview.unique_backlinks === 0 && (overview.pending_imports_count ?? 0) === 0 && (
        <div className="bg-blue-50 border border-brandBlue/30 rounded-xl p-4 flex items-center justify-between gap-4 text-sm">
          <span>Project chưa có dữ liệu backlink. Hãy upload 4 file CSV ở Data Sources.</span>
          <Link
            to="/data-sources"
            className="px-3 py-1.5 bg-brandBlue text-white text-xs font-semibold rounded-lg shrink-0"
          >
            Upload CSV
          </Link>
        </div>
      )}

      {error && (
        <div className="bg-red-50 border border-brandRed/30 text-brandRed px-4 py-3 rounded-lg text-sm">
          {error}
        </div>
      )}

      {loading && !overview ? (
        <div className="bg-white border border-borderSoft rounded-xl p-8 text-center text-slate-500">
          Đang tải số liệu tổng quan...
        </div>
      ) : (
        overview && (
          <>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <div className="bg-white border border-borderSoft rounded-xl p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-500">Raw Observations</span>
                  <HelpTooltip
                    title="Raw Observations"
                    description="Tổng số dòng backlink thô từ file SEMrush CSV (giữ nguyên mọi anchor/rel theo từng lần xuất hiện)."
                    guideHash="workflow"
                  />
                </div>
                <div className="text-2xl font-bold text-navy mt-1">{overview.raw_observations}</div>
              </div>
              <div className="bg-white border border-borderSoft rounded-xl p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-500">Unique Backlinks</span>
                  <HelpTooltip
                    title="Unique Backlinks"
                    description="Số cặp (Source URL chuẩn hóa → Target URL chuẩn hóa) duy nhất sau khi dedupe để đánh giá."
                    guideHash="workflow"
                  />
                </div>
                <div className="text-2xl font-bold text-brandBlue mt-1">{overview.unique_backlinks}</div>
              </div>
              <div className="bg-white border border-borderSoft rounded-xl p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-500">Unique Source Domains</span>
                  <HelpTooltip
                    title="Unique Source Domains"
                    description="Số registrable domain (chuẩn hóa PSL + IDNA) duy nhất trỏ về website mục tiêu."
                    guideHash="spam-rules"
                  />
                </div>
                <div className="text-2xl font-bold text-navy mt-1">{overview.unique_source_domains}</div>
              </div>
              <div className="bg-white border border-borderSoft rounded-xl p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-500">Auto Spam (Dry-run)</span>
                  <HelpTooltip
                    title="Auto Spam (Dry-run)"
                    description="Số backlink match SP01–SP06 và không nằm trong Whitelist/Partner. Mặc định Auto Disavow cấp URL, bỏ qua Crawl & AI."
                    guideHash="spam-rules"
                  />
                </div>
                <div className="text-2xl font-bold text-brandRed mt-1">{overview.auto_spam_count}</div>
              </div>
              <div className="bg-white border border-borderSoft rounded-xl p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-500">Manual Review</span>
                  <HelpTooltip
                    title="Manual Review"
                    description="Backlink có xung đột bảo vệ (Whitelist + Spam), High Value + High Risk, hoặc HTTP 403 cần rà soát thủ công."
                    guideHash="actions"
                  />
                </div>
                <div className="text-2xl font-bold text-brandAmber mt-1">{overview.manual_review_count}</div>
              </div>
              <div className="bg-white border border-borderSoft rounded-xl p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-500">Recovery Opportunities</span>
                  <HelpTooltip
                    title="Recovery Opportunities"
                    description="Link giá trị cao bị gỡ/lỗi kỹ thuật sau khi đã qua cổng Risk Gate. Thiếu rubric B/R/T sẽ giữ mức PENDING."
                    guideHash="quality-recovery"
                  />
                </div>
                <div className="text-2xl font-bold text-brandGreen mt-1">{overview.recovery_opportunities}</div>
              </div>
              <div className="bg-white border border-borderSoft rounded-xl p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-500">Whitelist Entries</span>
                  <HelpTooltip
                    title="Whitelist Entries"
                    description="Danh sách URL/Domain/Partner được bảo vệ — luôn chặn Auto Disavow."
                    guideHash="spam-rules"
                  />
                </div>
                <div className="text-2xl font-bold text-navy mt-1">{overview.whitelist_count}</div>
              </div>
              <div className="bg-white border border-borderSoft rounded-xl p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-500">Refdomains Imported</span>
                  <HelpTooltip
                    title="Refdomains Imported"
                    description="Số dòng Referring Domains đã import từ file backlinks_refdomains.csv để lấy Domain AS."
                    guideHash="spam-rules"
                  />
                </div>
                <div className="text-2xl font-bold text-navy mt-1">{overview.referring_domains_imported}</div>
              </div>
            </div>

            {overview.rule_counts && (
              <div className="bg-white border border-borderSoft rounded-xl p-5">
                <div className="flex items-center gap-2 mb-3">
                  <h2 className="text-sm font-bold text-navy">Phân bổ Hard Spam Rules (SP01–SP06 · Dry-run)</h2>
                  <HelpTooltip
                    title="Hard Spam Rules SP01–SP06"
                    description="Một backlink có thể match nhiều rule đồng thời. Nhấn Xem chi tiết để tra ngưỡng từng rule."
                    guideHash="spam-rules"
                  />
                </div>
                <div className="grid grid-cols-3 md:grid-cols-6 gap-3">
                  {Object.entries(overview.rule_counts).map(([ruleId, count]) => (
                    <div key={ruleId} className="bg-slate-50 border border-borderSoft rounded-lg p-3 text-center">
                      <div className="text-xs font-mono font-bold text-navy">{ruleId}</div>
                      <div className="text-lg font-bold text-brandRed mt-1">{count}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )
      )}

      {lastRun && (
        <div className="bg-white border border-borderSoft rounded-xl p-5">
          <h2 className="text-sm font-bold text-navy mb-2">Kết quả Full Audit Dry-run vừa chạy</h2>
          <pre className="text-xs bg-slate-50 p-3 rounded-lg overflow-x-auto">
            {JSON.stringify(lastRun, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
