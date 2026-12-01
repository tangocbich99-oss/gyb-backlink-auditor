import { FormEvent, useEffect, useState } from "react";
import { apiClient } from "../services/api";
import type { Project, SpamDryRunSummary, WhitelistEntryOut } from "../types/api";

export function SpamDisavowPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [summary, setSummary] = useState<SpamDryRunSummary | null>(null);
  const [whitelist, setWhitelist] = useState<WhitelistEntryOut[]>([]);
  const [entryType, setEntryType] = useState("domain");
  const [entryValue, setEntryValue] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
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
        setWhitelist(await apiClient.listWhitelist(selectedProjectId));
      } catch (err) {
        setError(err instanceof Error ? err.message : "Không thể tải whitelist.");
      }
    })();
  }, [selectedProjectId]);

  async function handleRunDryRun() {
    if (!selectedProjectId) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiClient.runSpamDryRun(selectedProjectId);
      setSummary(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Chạy spam dry-run thất bại.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAddWhitelist(e: FormEvent) {
    e.preventDefault();
    if (!selectedProjectId || !entryValue.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await apiClient.addWhitelist({
        project_id: selectedProjectId,
        entry_type: entryType,
        value: entryValue.trim(),
        reason: reason.trim() || undefined,
      });
      setEntryValue("");
      setReason("");
      setWhitelist(await apiClient.listWhitelist(selectedProjectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể thêm whitelist.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6 max-w-5xl">
      <div className="flex items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-[24px] font-bold text-navy">Spam & Disavow</h1>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-brandAmber border border-brandAmber/20">
              Dry-run Benchmark (Phase 3)
            </span>
          </div>
          <p className="text-slate-600 mt-1">
            Auto Spam = Auto Disavow cấp URL, bỏ qua Crawl và AI. Whitelist/Partner chặn Auto Disavow.
          </p>
        </div>
        <button
          type="button"
          disabled={busy || !selectedProjectId}
          onClick={handleRunDryRun}
          className="px-4 py-2 bg-brandBlue text-white font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50"
        >
          {busy ? "Đang đánh giá..." : "Chạy Spam Dry-run"}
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

      {summary && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="bg-white border border-borderSoft rounded-xl p-4">
            <div className="text-xs text-slate-500">Tổng backlink đánh giá</div>
            <div className="text-xl font-bold text-navy mt-1">{summary.total_backlinks_evaluated}</div>
          </div>
          <div className="bg-white border border-borderSoft rounded-xl p-4">
            <div className="text-xs text-slate-500">Auto Spam (URL / Domain)</div>
            <div className="text-xl font-bold text-brandRed mt-1">
              {summary.auto_spam_unique_urls} / {summary.auto_spam_unique_domains}
            </div>
          </div>
          <div className="bg-white border border-borderSoft rounded-xl p-4">
            <div className="text-xs text-slate-500">Xung đột bảo vệ (Review)</div>
            <div className="text-xl font-bold text-brandAmber mt-1">{summary.protected_conflict_count}</div>
          </div>
          <div className="bg-white border border-borderSoft rounded-xl p-4">
            <div className="text-xs text-slate-500">Rule Breakdown</div>
            <div className="text-xs font-mono text-slate-700 mt-1">
              {Object.entries(summary.rule_counts)
                .map(([k, v]) => `${k}:${v}`)
                .join(" · ")}
            </div>
          </div>
        </div>
      )}

      <form
        onSubmit={handleAddWhitelist}
        className="bg-white border border-borderSoft rounded-xl p-5 grid grid-cols-1 md:grid-cols-4 gap-4 items-end"
      >
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Loại bảo vệ</label>
          <select
            value={entryType}
            onChange={(e) => setEntryType(e.target.value)}
            className="w-full px-3 py-2 border border-borderSoft rounded-lg text-sm bg-white"
          >
            <option value="domain">Domain</option>
            <option value="url">URL</option>
            <option value="partner">Partner</option>
          </select>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Giá trị (URL / Domain)</label>
          <input
            type="text"
            value={entryValue}
            onChange={(e) => setEntryValue(e.target.value)}
            placeholder="VD: vnreview.vn"
            className="w-full px-3 py-2 border border-borderSoft rounded-lg text-sm"
            required
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Lý do</label>
          <input
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="VD: Đối tác báo chí"
            className="w-full px-3 py-2 border border-borderSoft rounded-lg text-sm"
          />
        </div>
        <button
          type="submit"
          disabled={busy || !selectedProjectId}
          className="px-4 py-2 bg-brandGreen text-white font-medium rounded-lg hover:bg-green-800 disabled:opacity-50"
        >
          Thêm Whitelist
        </button>
      </form>

      <div className="bg-white border border-borderSoft rounded-xl overflow-hidden">
        <table className="w-full text-left border-collapse text-[13px]">
          <thead className="bg-navy text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Loại</th>
              <th className="px-4 py-3 font-semibold">Giá trị chuẩn hóa</th>
              <th className="px-4 py-3 font-semibold">Lý do</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderSoft">
            {whitelist.length === 0 ? (
              <tr>
                <td colSpan={3} className="px-4 py-5 text-center text-slate-500">
                  Chưa có mục whitelist nào.
                </td>
              </tr>
            ) : (
              whitelist.map((w) => (
                <tr key={w.id}>
                  <td className="px-4 py-3 font-mono text-xs">{w.entry_type}</td>
                  <td className="px-4 py-3 text-slate-900">{w.normalized_value}</td>
                  <td className="px-4 py-3 text-slate-600">{w.reason ?? "—"}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
