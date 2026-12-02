import { useCallback, useEffect, useState } from "react";
import { UploadCloud } from "lucide-react";
import { apiClient } from "../services/api";
import { useProject } from "../stores/ProjectContext";
import type { ImportRecordOut } from "../types/api";

const SOURCE_TYPES = [
  { value: "semrush_backlinks", label: "SEMrush Backlinks" },
  { value: "semrush_refdomains", label: "SEMrush Refdomains" },
  { value: "semrush_anchors", label: "SEMrush Anchors" },
  { value: "semrush_pages", label: "SEMrush Pages" },
];

interface QueuedFile {
  file: File;
  sourceType: string;
}

async function detectSemrushSourceType(file: File): Promise<string> {
  try {
    const firstChunk = await file.slice(0, 1024).text();
    const headerLine = (firstChunk.split(/\r?\n/)[0] ?? "").toLowerCase();
    if (headerLine.includes("target url") && headerLine.includes("page ascore")) {
      return "semrush_backlinks";
    }
    if (headerLine.includes("domain ascore") && headerLine.includes("ip address")) {
      return "semrush_refdomains";
    }
    if (headerLine.includes("response code") && headerLine.includes("source url")) {
      return "semrush_pages";
    }
    if (headerLine.includes("anchor") && headerLine.includes("domains") && !headerLine.includes("source url")) {
      return "semrush_anchors";
    }
  } catch {
    // Fallback to filename detection below
  }

  const name = file.name.toLowerCase();
  if (name.includes("refdomain")) return "semrush_refdomains";
  if (name.includes("anchor")) return "semrush_anchors";
  if (name.includes("page")) return "semrush_pages";
  return "semrush_backlinks";
}

export function DataSourcesPage() {
  const { selectedProjectId, selectedProject } = useProject();
  const [queuedFiles, setQueuedFiles] = useState<QueuedFile[]>([]);
  const [imports, setImports] = useState<ImportRecordOut[]>([]);
  const [batchReport, setBatchReport] = useState<Record<string, unknown> | null>(null);
  const [r2Enabled, setR2Enabled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadImports = useCallback(async () => {
    if (!selectedProjectId) {
      setImports([]);
      return;
    }
    try {
      setImports(await apiClient.listImports(selectedProjectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải lịch sử import.");
    }
  }, [selectedProjectId]);

  useEffect(() => {
    void loadImports();
    void apiClient.getHealth().then((h) => setR2Enabled(Boolean(h.r2_enabled))).catch(() => {});
  }, [loadImports]);

  async function handleFilesSelected(fileList: FileList | null) {
    if (!fileList || fileList.length === 0) return;
    const detected: QueuedFile[] = [];
    for (const f of Array.from(fileList)) {
      const sourceType = await detectSemrushSourceType(f);
      detected.push({ file: f, sourceType });
    }
    setQueuedFiles(detected);
    setError(null);
  }

  async function handleBatchUploadAndConfirm() {
    if (!selectedProjectId || queuedFiles.length === 0) return;
    setBusy(true);
    setError(null);
    setStatusMsg("Đang upload & xử lý từng phần (chunked) để tương thích Vercel...");
    try {
      let snapshotId: string | undefined;
      const snapshotLabel = `Batch ${new Date().toLocaleString("vi-VN")}`;
      const reports: Record<string, unknown>[] = [];
      const MAX_CHUNK_BYTES = 1_200_000;

      for (const item of queuedFiles) {
        const text = await item.file.text();
        const lines = text.split(/\r?\n/).filter((l) => l.length > 0);
        if (lines.length <= 1) continue;
        const header = lines[0];
        let importId: string | undefined;
        let currentLines: string[] = [header];
        let currentBytes = header.length + 1;

        for (let i = 1; i < lines.length; i++) {
          const line = lines[i];
          const isLastLine = i === lines.length - 1;
          if (currentBytes + line.length + 1 > MAX_CHUNK_BYTES && currentLines.length > 1) {
            setStatusMsg(`Đang nạp ${item.file.name} (dòng ${i}/${lines.length - 1})...`);
            const res = await apiClient.ingestCsvChunk({
              project_id: selectedProjectId,
              snapshot_id: snapshotId,
              snapshot_label: snapshotLabel,
              source_type: item.sourceType,
              filename: item.file.name,
              csv_chunk_text: currentLines.join("\n"),
              is_final_chunk: false,
              import_id: importId,
            });
            snapshotId = res.snapshot_id;
            importId = res.import_id;
            currentLines = [header];
            currentBytes = header.length + 1;
          }
          currentLines.push(line);
          currentBytes += line.length + 1;

          if (isLastLine) {
            setStatusMsg(`Đang hoàn tất ${item.file.name}...`);
            const res = await apiClient.ingestCsvChunk({
              project_id: selectedProjectId,
              snapshot_id: snapshotId,
              snapshot_label: snapshotLabel,
              source_type: item.sourceType,
              filename: item.file.name,
              csv_chunk_text: currentLines.join("\n"),
              is_final_chunk: true,
              import_id: importId,
            });
            snapshotId = res.snapshot_id;
            reports.push({ filename: item.file.name, total_rows: res.row_count_so_far, ...res.chunk_report });
          }
        }
      }

      setBatchReport({ snapshot_id: snapshotId, files: reports });
      setQueuedFiles([]);
      setStatusMsg("Hoàn tất! Dữ liệu đã sẵn sàng để chạy Audit ở trang Overview.");
      await loadImports();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Batch upload thất bại.");
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmExistingPending() {
    const pendingIds = imports.filter((i) => i.status === "validated").map((i) => i.id);
    if (!selectedProjectId || pendingIds.length === 0) return;
    setBusy(true);
    setError(null);
    setStatusMsg(`Đang confirm ${pendingIds.length} file đang chờ vào 1 Snapshot...`);
    try {
      const conf = await apiClient.batchConfirmImports(
        selectedProjectId,
        pendingIds,
        `Batch Confirm ${new Date().toLocaleString("vi-VN")}`,
      );
      setBatchReport(conf as unknown as Record<string, unknown>);
      setStatusMsg("Đã confirm tất cả file vào Snapshot!");
      await loadImports();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Confirm hàng loạt thất bại.");
    } finally {
      setBusy(false);
    }
  }

  const pendingValidatedCount = imports.filter((i) => i.status === "validated").length;

  return (
    <div className="space-y-6 max-w-5xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-[24px] font-bold text-navy">Data Sources & Batch CSV Import</h1>
          <p className="text-slate-600 mt-1">
            Chọn cùng lúc tối đa 4 file SEMrush CSV ({selectedProject ? selectedProject.normalized_domain : "chọn project ở sidebar"}). Hệ thống tự nhận diện loại file theo header và confirm vào 1 Snapshot.
          </p>
        </div>
        <span
          className={`px-3 py-1 rounded-full text-xs font-semibold border ${
            r2Enabled
              ? "bg-green-50 text-brandGreen border-brandGreen/20"
              : "bg-slate-100 text-slate-700 border-borderSoft"
          }`}
        >
          Storage: {r2Enabled ? "Cloudflare R2 Active" : "Local / Chunked Mode"}
        </span>
      </div>

      {pendingValidatedCount > 0 && (
        <div className="bg-amber-50 border border-brandAmber/30 rounded-xl p-4 flex items-center justify-between gap-4">
          <div className="text-sm text-slate-800">
            Hiện có <strong>{pendingValidatedCount}</strong> file đã upload (`validated`) nhưng chưa confirm vào Snapshot.
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={handleConfirmExistingPending}
            className="px-4 py-2 bg-brandGreen text-white text-xs font-semibold rounded-lg hover:bg-green-800 disabled:opacity-50 shrink-0"
          >
            Confirm tất cả ({pendingValidatedCount} file)
          </button>
        </div>
      )}

      <div className="bg-white border-2 border-dashed border-borderSoft rounded-xl p-6 space-y-4">
        <label className="flex flex-col items-center justify-center cursor-pointer py-4">
          <UploadCloud className="w-9 h-9 text-brandBlue mb-2" />
          <span className="text-sm font-semibold text-navy">Chọn cùng lúc nhiều file SEMrush CSV</span>
          <span className="text-xs text-slate-500 mt-1">
            Hỗ trợ định dạng tương tự bộ Hoàng Long Computer (`backlinks.csv`, `_anchors.csv`, `_pages.csv`, `_refdomains.csv`)
          </span>
          <input
            type="file"
            multiple
            accept=".csv"
            onChange={(e) => void handleFilesSelected(e.target.files)}
            className="hidden"
          />
        </label>

        {queuedFiles.length > 0 && (
          <div className="space-y-3 border-t border-borderSoft pt-4">
            <div className="text-xs font-semibold text-slate-700">
              Đã chọn {queuedFiles.length} file (tự động nhận diện):
            </div>
            <div className="space-y-2">
              {queuedFiles.map((item, idx) => (
                <div
                  key={`${item.file.name}-${idx}`}
                  className="flex items-center justify-between gap-3 bg-slate-50 px-3 py-2 rounded-lg text-xs"
                >
                  <span className="font-mono text-slate-800 truncate">{item.file.name}</span>
                  <select
                    value={item.sourceType}
                    onChange={(e) => {
                      const next = [...queuedFiles];
                      next[idx] = { ...next[idx], sourceType: e.target.value };
                      setQueuedFiles(next);
                    }}
                    className="px-2 py-1 border border-borderSoft rounded bg-white"
                  >
                    {SOURCE_TYPES.map((t) => (
                      <option key={t.value} value={t.value}>
                        {t.label}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </div>
            <button
              type="button"
              disabled={busy || !selectedProjectId}
              onClick={handleBatchUploadAndConfirm}
              className="px-5 py-2.5 bg-brandBlue text-white text-sm font-semibold rounded-lg hover:bg-blue-700 disabled:opacity-50"
            >
              {busy ? "Đang xử lý..." : `Upload & Confirm Snapshot (${queuedFiles.length} file)`}
            </button>
          </div>
        )}
      </div>

      {statusMsg && (
        <div className="bg-blue-50 border border-brandBlue/30 text-brandBlue px-4 py-3 rounded-lg text-sm">
          {statusMsg}
        </div>
      )}

      {error && (
        <div className="bg-red-50 border border-brandRed/30 text-brandRed px-4 py-3 rounded-lg text-sm">
          {error}
        </div>
      )}

      {batchReport && (
        <div className="bg-white border border-borderSoft rounded-xl p-5">
          <h2 className="text-sm font-bold text-navy mb-2">Data Quality Report (Batch Snapshot)</h2>
          <pre className="text-xs bg-slate-50 p-3 rounded-lg overflow-x-auto">
            {JSON.stringify(batchReport, null, 2)}
          </pre>
        </div>
      )}

      <div className="bg-white border border-borderSoft rounded-xl overflow-hidden">
        <table className="w-full text-left border-collapse text-[13px]">
          <thead className="bg-navy text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">File</th>
              <th className="px-4 py-3 font-semibold">Loại</th>
              <th className="px-4 py-3 font-semibold">Số dòng</th>
              <th className="px-4 py-3 font-semibold">Trạng thái</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderSoft">
            {imports.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                  Chưa có file nào được import cho project này.
                </td>
              </tr>
            ) : (
              imports.map((item) => (
                <tr key={item.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-medium text-slate-900">{item.filename}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-700">{item.source_type}</td>
                  <td className="px-4 py-3 text-slate-700">{item.row_count ?? "NULL"}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium ${
                        item.status === "confirmed"
                          ? "bg-green-50 text-brandGreen"
                          : "bg-amber-50 text-brandAmber"
                      }`}
                    >
                      {item.status}
                    </span>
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
