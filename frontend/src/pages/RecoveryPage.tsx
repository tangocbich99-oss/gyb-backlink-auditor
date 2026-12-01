import { useEffect, useState } from "react";
import { apiClient } from "../services/api";
import type { Project, RecoveryOpportunityOut } from "../types/api";

export function RecoveryPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [items, setItems] = useState<RecoveryOpportunityOut[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const res = await apiClient.listProjects(1, 50);
        setProjects(res.items);
        if (res.items.length > 0) setSelectedProjectId(res.items[0].id);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Không thể tải danh sách project.");
      }
    })();
  }, []);

  async function loadRecovery(pid: string) {
    if (!pid) return;
    try {
      setItems(await apiClient.listRecovery(pid));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải recovery opportunities.");
    }
  }

  useEffect(() => {
    void loadRecovery(selectedProjectId);
  }, [selectedProjectId]);

  async function handleRunDecision() {
    if (!selectedProjectId) return;
    setBusy(true);
    setError(null);
    try {
      await apiClient.runDecisionDryRun(selectedProjectId);
      await loadRecovery(selectedProjectId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Chạy decision dry-run thất bại.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6 max-w-5xl">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-[24px] font-bold text-navy">Recovery Opportunities</h1>
          <p className="text-slate-600 mt-1">
            Chỉ tạo cơ hội khôi phục sau khi qua cổng Risk Gate. Thiếu rubric B/R/T giữ trạng thái `PENDING`.
          </p>
        </div>
        <button
          type="button"
          disabled={busy || !selectedProjectId}
          onClick={handleRunDecision}
          className="px-4 py-2 bg-brandBlue text-white font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50"
        >
          {busy ? "Đang tính..." : "Chạy Decision & Recovery Dry-run"}
        </button>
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

      <div className="bg-white border border-borderSoft rounded-xl overflow-hidden">
        <table className="w-full text-left border-collapse text-[13px]">
          <thead className="bg-navy text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Loại Recovery</th>
              <th className="px-4 py-3 font-semibold">Priority</th>
              <th className="px-4 py-3 font-semibold">RP Score</th>
              <th className="px-4 py-3 font-semibold">Trạng thái xác minh</th>
              <th className="px-4 py-3 font-semibold">Lý do</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderSoft">
            {items.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                  Chưa có cơ hội recovery nào (hoặc chưa đủ bằng chứng High Value + Lost/Removed).
                </td>
              </tr>
            ) : (
              items.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 font-mono text-xs">{r.recovery_type}</td>
                  <td className="px-4 py-3 font-semibold">{r.priority_tier}</td>
                  <td className="px-4 py-3">{r.rp_score ?? "NULL"}</td>
                  <td className="px-4 py-3 font-mono text-xs">{r.verification_status}</td>
                  <td className="px-4 py-3 text-slate-600">{r.reason ?? "—"}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
