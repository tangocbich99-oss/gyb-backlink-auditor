import { useCallback, useEffect, useState } from "react";
import { apiClient } from "../services/api";
import { useProject } from "../stores/ProjectContext";
import type { ExportRecordOut } from "../types/api";

const EXPORT_BUTTONS = [
  { type: "disavow_txt", label: "Xuất disavow.txt (UTF-8)" },
  { type: "master_xlsx", label: "Xuất Master Backlink Audit Report.xlsx" },
  { type: "recovery_xlsx", label: "Xuất Backlink Recovery Report.xlsx" },
  { type: "config_json", label: "Xuất Audit Configuration.json" },
];

export function ReportsPage() {
  const { selectedProjectId, selectedProject } = useProject();
  const [exportsList, setExportsList] = useState<ExportRecordOut[]>([]);
  const [existingDisavow, setExistingDisavow] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadExports = useCallback(async () => {
    if (!selectedProjectId) {
      setExportsList([]);
      return;
    }
    try {
      setExportsList(await apiClient.listExports(selectedProjectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh sách export.");
    }
  }, [selectedProjectId]);

  useEffect(() => {
    void loadExports();
  }, [loadExports]);

  async function handleExport(exportType: string) {
    if (!selectedProjectId) return;
    setBusy(true);
    setError(null);
    try {
      await apiClient.createExport({
        project_id: selectedProjectId,
        export_type: exportType,
        existing_disavow_text: exportType === "disavow_txt" && existingDisavow.trim() ? existingDisavow : undefined,
      });
      await loadExports();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Xuất báo cáo thất bại.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h1 className="text-[24px] font-bold text-navy">Reports & Disavow Export</h1>
        <p className="text-slate-600 mt-1">
          Dự án: {selectedProject ? selectedProject.normalized_domain : "—"}. Không tự upload lên Google; xuất bản Draft additions only nếu file disavow hiện có chưa được xác nhận.
        </p>
      </div>

      <div className="bg-white border border-borderSoft rounded-xl p-5 space-y-4">
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">
            Nội dung file disavow hiện có (tùy chọn để merge không xóa entry cũ)
          </label>
          <textarea
            value={existingDisavow}
            onChange={(e) => setExistingDisavow(e.target.value)}
            rows={3}
            placeholder="domain:old-spam.com"
            className="w-full px-3 py-2 border border-borderSoft rounded-lg text-xs font-mono"
          />
        </div>

        <div className="flex flex-wrap gap-3">
          {EXPORT_BUTTONS.map((btn) => (
            <button
              key={btn.type}
              type="button"
              disabled={busy || !selectedProjectId}
              onClick={() => handleExport(btn.type)}
              className="px-4 py-2 bg-brandBlue text-white text-sm font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50"
            >
              {btn.label}
            </button>
          ))}
        </div>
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
              <th className="px-4 py-3 font-semibold">Loại báo cáo</th>
              <th className="px-4 py-3 font-semibold">Metadata</th>
              <th className="px-4 py-3 font-semibold">Tải xuống</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderSoft">
            {exportsList.length === 0 ? (
              <tr>
                <td colSpan={3} className="px-4 py-6 text-center text-slate-500">
                  Chưa có file báo cáo nào được xuất.
                </td>
              </tr>
            ) : (
              exportsList.map((ex) => (
                <tr key={ex.id}>
                  <td className="px-4 py-3 font-mono text-xs font-semibold">{ex.export_type}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-600">
                    {JSON.stringify(ex.metadata_payload ?? {})}
                  </td>
                  <td className="px-4 py-3">
                    <a
                      href={apiClient.getExportDownloadUrl(ex.id)}
                      className="text-brandBlue font-medium hover:underline"
                    >
                      Tải file
                    </a>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
