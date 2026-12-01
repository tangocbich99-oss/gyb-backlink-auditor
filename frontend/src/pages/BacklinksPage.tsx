import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiClient } from "../services/api";
import { useProject } from "../stores/ProjectContext";
import type { BacklinkListItem } from "../types/api";

const WORKBENCH_TABS = [
  { key: "", label: "Tất cả" },
  { key: "AUTO_DISAVOW", label: "Auto Disavow" },
  { key: "MANUAL_REVIEW", label: "Manual Review" },
  { key: "PROTECT", label: "High-value / Protect" },
  { key: "RECOVER_OUTREACH", label: "Recovery" },
  { key: "MONITOR", label: "Monitor" },
  { key: "EXCLUDE", label: "Excluded" },
];

export function BacklinksPage() {
  const { selectedProjectId } = useProject();
  const [actionFilter, setActionFilter] = useState("");
  const [search, setSearch] = useState("");
  const [items, setItems] = useState<BacklinkListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<BacklinkListItem | null>(null);
  const [overrideAction, setOverrideAction] = useState("KEEP");
  const [overrideReason, setOverrideReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadBacklinks = useCallback(async () => {
    if (!selectedProjectId) {
      setItems([]);
      setTotal(0);
      return;
    }
    try {
      const res = await apiClient.listBacklinks(
        selectedProjectId,
        actionFilter || undefined,
        page,
        20,
        search,
      );
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh sách backlinks.");
    }
  }, [selectedProjectId, actionFilter, page, search]);

  useEffect(() => {
    void loadBacklinks();
  }, [loadBacklinks]);

  async function handleOverride(e: FormEvent) {
    e.preventDefault();
    if (!selected || !overrideReason.trim() || !selectedProjectId) return;
    try {
      await apiClient.overrideBacklink(selected.id, selectedProjectId, {
        actor: "seo_specialist",
        reason: overrideReason.trim(),
        after_action: overrideAction,
      });
      setOverrideReason("");
      setSelected(null);
      await loadBacklinks();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Override thất bại.");
    }
  }

  async function handleQuickWhitelist(domain: string) {
    if (!selectedProjectId) return;
    try {
      await apiClient.addWhitelist({
        project_id: selectedProjectId,
        entry_type: "domain",
        value: domain,
        reason: "Added from Backlink Workbench",
      });
      setSelected(null);
      await loadBacklinks();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể thêm whitelist.");
    }
  }

  return (
    <div className="space-y-5 max-w-6xl">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-[24px] font-bold text-navy">Backlink Workbench</h1>
          <p className="text-slate-600 mt-1">
            Hợp nhất Backlinks, Spam & Disavow, Manual Review, High-value và Recovery. Tổng: {total}.
          </p>
        </div>

        <input
          type="text"
          value={search}
          onChange={(e) => {
            setPage(1);
            setSearch(e.target.value);
          }}
          placeholder="Tìm theo Source URL..."
          className="px-3 py-2 border border-borderSoft rounded-lg text-sm bg-white w-72"
        />
      </div>

      <div className="flex flex-wrap gap-2">
        {WORKBENCH_TABS.map((t) => (
          <button
            key={t.key || "all"}
            type="button"
            onClick={() => {
              setPage(1);
              setActionFilter(t.key);
            }}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
              actionFilter === t.key
                ? "bg-navy text-white border-navy"
                : "bg-white text-slate-700 border-borderSoft hover:bg-slate-100"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {error && (
        <div className="bg-red-50 border border-brandRed/30 text-brandRed px-4 py-3 rounded-lg text-sm">
          {error}
        </div>
      )}

      <div className="bg-white border border-borderSoft rounded-xl overflow-hidden">
        <table className="w-full text-left border-collapse text-[12px]">
          <thead className="bg-navy text-white">
            <tr>
              <th className="px-3 py-3 font-semibold">Source URL</th>
              <th className="px-3 py-3 font-semibold">Anchor</th>
              <th className="px-3 py-3 font-semibold">Page AS</th>
              <th className="px-3 py-3 font-semibold">Rules</th>
              <th className="px-3 py-3 font-semibold">Action</th>
              <th className="px-3 py-3 font-semibold">Status</th>
              <th className="px-3 py-3 font-semibold">Chi tiết</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderSoft">
            {items.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-6 text-center text-slate-500">
                  Không có dữ liệu backlink khớp bộ lọc.
                </td>
              </tr>
            ) : (
              items.map((item) => (
                <tr key={item.id} className="hover:bg-slate-50">
                  <td className="px-3 py-2.5 font-mono max-w-[260px] truncate" title={item.normalized_source_url}>
                    {item.normalized_source_url}
                  </td>
                  <td className="px-3 py-2.5 max-w-[180px] truncate" title={item.anchor_text ?? ""}>
                    {item.anchor_text ?? <span className="text-slate-400">NULL</span>}
                  </td>
                  <td className="px-3 py-2.5 font-mono">{item.page_as ?? "NULL"}</td>
                  <td className="px-3 py-2.5 font-mono text-[11px]">
                    {item.matched_rules && item.matched_rules.length > 0 ? item.matched_rules.join(", ") : "—"}
                  </td>
                  <td className="px-3 py-2.5 font-semibold">
                    {item.decision?.primary_action ?? "NOT_EVALUATED"}
                  </td>
                  <td className="px-3 py-2.5 text-[11px]">
                    {item.decision?.link_status ?? (item.is_lost ? "LOST_REPORTED" : "ACTIVE_REPORTED")}
                  </td>
                  <td className="px-3 py-2.5">
                    <button
                      type="button"
                      onClick={() => setSelected(item)}
                      className="text-brandBlue font-medium hover:underline"
                    >
                      Chi tiết
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between text-xs text-slate-600">
        <span>Trang {page}</span>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="px-3 py-1.5 border border-borderSoft rounded-lg bg-white disabled:opacity-50"
          >
            Trước
          </button>
          <button
            type="button"
            disabled={page * 20 >= total}
            onClick={() => setPage((p) => p + 1)}
            className="px-3 py-1.5 border border-borderSoft rounded-lg bg-white disabled:opacity-50"
          >
            Sau
          </button>
        </div>
      </div>

      {selected && (
        <div className="bg-white border border-brandBlue/40 rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-navy">Detail Drawer & Manual Override</h2>
            <button type="button" onClick={() => setSelected(null)} className="text-xs text-slate-500">
              Đóng
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs bg-slate-50 p-3 rounded-lg">
            <div><strong>Primary Action:</strong> {selected.decision?.primary_action ?? "—"}</div>
            <div><strong>Reason:</strong> {selected.decision?.reason ?? "—"}</div>
            <div><strong>Risk / Quality:</strong> {selected.decision?.risk_status} / {selected.decision?.quality_status}</div>
            <div><strong>Protection / Link Status:</strong> {selected.decision?.protection_status} / {selected.decision?.link_status}</div>
            <div><strong>Anchor:</strong> {selected.anchor_text ?? "NULL"}</div>
            <div><strong>Page AS / Ext / Int:</strong> {selected.page_as ?? "NULL"} / {selected.external_links ?? "NULL"} / {selected.internal_links ?? "NULL"}</div>
            <div className="md:col-span-2 break-all"><strong>Source URL:</strong> {selected.normalized_source_url}</div>
            <div className="md:col-span-2 break-all"><strong>Target URL:</strong> {selected.normalized_target_url}</div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => void handleQuickWhitelist(selected.source_domain)}
              className="px-3 py-1.5 bg-brandGreen text-white text-xs font-medium rounded-lg hover:bg-green-800"
            >
              Whitelist Domain ({selected.source_domain})
            </button>
          </div>

          <form onSubmit={handleOverride} className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
            <select
              value={overrideAction}
              onChange={(e) => setOverrideAction(e.target.value)}
              className="px-3 py-2 border border-borderSoft rounded-lg text-sm bg-white"
            >
              <option value="KEEP">KEEP</option>
              <option value="PROTECT">PROTECT</option>
              <option value="DISAVOW_REVIEW">DISAVOW_REVIEW</option>
              <option value="IGNORE">IGNORE</option>
            </select>
            <input
              type="text"
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              placeholder="Lý do override..."
              className="px-3 py-2 border border-borderSoft rounded-lg text-sm"
              required
            />
            <button type="submit" className="px-4 py-2 bg-brandBlue text-white text-sm font-medium rounded-lg">
              Lưu Override
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
