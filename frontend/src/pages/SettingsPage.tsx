import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiClient } from "../services/api";
import { useProject } from "../stores/ProjectContext";
import type { RuleConfigSummary, WhitelistEntryOut } from "../types/api";

export function SettingsPage() {
  const { projects, selectedProjectId } = useProject();
  const [rules, setRules] = useState<RuleConfigSummary[]>([]);
  const [whitelist, setWhitelist] = useState<WhitelistEntryOut[]>([]);
  const [entryType, setEntryType] = useState("domain");
  const [entryValue, setEntryValue] = useState("");
  const [reason, setReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadWhitelist = useCallback(async () => {
    if (!selectedProjectId) {
      setWhitelist([]);
      return;
    }
    try {
      setWhitelist(await apiClient.listWhitelist(selectedProjectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải whitelist.");
    }
  }, [selectedProjectId]);

  useEffect(() => {
    void (async () => {
      try {
        setRules(await apiClient.listRules());
      } catch (err) {
        setError(err instanceof Error ? err.message : "Không thể tải cấu hình rules.");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  useEffect(() => {
    void loadWhitelist();
  }, [loadWhitelist]);

  async function handleAddWhitelist(e: FormEvent) {
    e.preventDefault();
    if (!selectedProjectId || !entryValue.trim()) return;
    try {
      await apiClient.addWhitelist({
        project_id: selectedProjectId,
        entry_type: entryType,
        value: entryValue.trim(),
        reason: reason.trim() || undefined,
      });
      setEntryValue("");
      setReason("");
      await loadWhitelist();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể thêm whitelist.");
    }
  }

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h1 className="text-[24px] font-bold text-navy">Settings, Whitelist & Rule Versions</h1>
        <p className="text-slate-600 mt-1">
          Quản lý Whitelist bảo vệ link, danh sách Projects ({projects.length}) và cấu hình rule `1.0-draft`.
        </p>
      </div>

      {error && (
        <div className="bg-red-50 border border-brandRed/30 text-brandRed px-4 py-3 rounded-lg text-sm">
          {error}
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
          <label className="block text-xs font-semibold text-slate-700 mb-1">Giá trị</label>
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
          disabled={!selectedProjectId}
          className="px-4 py-2 bg-brandGreen text-white font-medium rounded-lg hover:bg-green-800 disabled:opacity-50"
        >
          Thêm Whitelist
        </button>
      </form>

      <div className="bg-white border border-borderSoft rounded-xl overflow-hidden">
        <table className="w-full text-left border-collapse text-[13px]">
          <thead className="bg-navy text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Whitelist Loại</th>
              <th className="px-4 py-3 font-semibold">Giá trị chuẩn hóa</th>
              <th className="px-4 py-3 font-semibold">Lý do</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderSoft">
            {whitelist.length === 0 ? (
              <tr>
                <td colSpan={3} className="px-4 py-4 text-center text-slate-500">
                  Chưa có mục whitelist nào.
                </td>
              </tr>
            ) : (
              whitelist.map((w) => (
                <tr key={w.id}>
                  <td className="px-4 py-2.5 font-mono text-xs">{w.entry_type}</td>
                  <td className="px-4 py-2.5">{w.normalized_value}</td>
                  <td className="px-4 py-2.5 text-slate-600">{w.reason ?? "—"}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="bg-white border border-borderSoft rounded-xl overflow-hidden">
        <table className="w-full text-left border-collapse text-[13px]">
          <thead className="bg-navy text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">File cấu hình</th>
              <th className="px-4 py-3 font-semibold">Version</th>
              <th className="px-4 py-3 font-semibold">Production Enabled</th>
              <th className="px-4 py-3 font-semibold">SHA-256</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderSoft">
            {loading ? (
              <tr>
                <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                  Đang tải cấu hình...
                </td>
              </tr>
            ) : (
              rules.map((r) => (
                <tr key={r.name} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-mono text-xs font-medium text-slate-900">{r.name}</td>
                  <td className="px-4 py-3 text-slate-700">{r.version}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium ${
                        r.production_enabled
                          ? "bg-green-50 text-brandGreen border border-brandGreen/20"
                          : "bg-amber-50 text-brandAmber border border-brandAmber/20"
                      }`}
                    >
                      {r.production_enabled ? "Enabled" : "Draft / Dry-run only"}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-500">{r.sha256.slice(0, 16)}...</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
