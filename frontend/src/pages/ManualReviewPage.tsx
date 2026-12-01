import { useEffect, useState } from "react";
import { apiClient } from "../services/api";
import type { BacklinkListItem, Project } from "../types/api";

export function ManualReviewPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [items, setItems] = useState<BacklinkListItem[]>([]);
  const [total, setTotal] = useState(0);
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

  useEffect(() => {
    if (!selectedProjectId) return;
    void (async () => {
      try {
        const data = await apiClient.listBacklinks(selectedProjectId, "MANUAL_REVIEW", 1, 50);
        setItems(data.items);
        setTotal(data.total);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Không thể tải hàng đợi Manual Review.");
      }
    })();
  }, [selectedProjectId]);

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h1 className="text-[24px] font-bold text-navy">Manual Review</h1>
        <p className="text-slate-600 mt-1">
          Các backlink có xung đột bảo vệ (Whitelist/Partner + Spam) hoặc High Value + High Risk. Tổng: {total}.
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

      <div className="bg-white border border-borderSoft rounded-xl overflow-hidden">
        <table className="w-full text-left border-collapse text-[13px]">
          <thead className="bg-navy text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Source URL</th>
              <th className="px-4 py-3 font-semibold">Risk</th>
              <th className="px-4 py-3 font-semibold">Protection</th>
              <th className="px-4 py-3 font-semibold">Lý do</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderSoft">
            {items.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                  Không có backlink nào trong hàng đợi Manual Review.
                </td>
              </tr>
            ) : (
              items.map((item) => (
                <tr key={item.id}>
                  <td className="px-4 py-3 font-mono text-xs text-slate-900 break-all">
                    {item.normalized_source_url}
                  </td>
                  <td className="px-4 py-3 text-xs font-semibold text-brandAmber">
                    {item.decision?.risk_status ?? "UNKNOWN"}
                  </td>
                  <td className="px-4 py-3 text-xs">{item.decision?.protection_status ?? "—"}</td>
                  <td className="px-4 py-3 text-xs text-slate-600">{item.decision?.reason ?? "—"}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
