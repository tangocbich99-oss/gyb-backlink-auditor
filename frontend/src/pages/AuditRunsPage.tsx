import { useEffect, useState } from "react";
import { apiClient } from "../services/api";
import type { Project } from "../types/api";

export function AuditRunsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [output, setOutput] = useState<Record<string, unknown> | null>(null);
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

  async function runStage(stage: "spam" | "decision") {
    if (!selectedProjectId) return;
    setBusy(true);
    setError(null);
    try {
      const res =
        stage === "spam"
          ? await apiClient.runSpamDryRun(selectedProjectId)
          : await apiClient.runDecisionDryRun(selectedProjectId);
      setOutput(res as unknown as Record<string, unknown>);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Thực thi audit thất bại.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h1 className="text-[24px] font-bold text-navy">Audit Runs (Dry-run Pipeline)</h1>
        <p className="text-slate-600 mt-1">
          Chạy tuần tự Rule-first: Spam Dry-run → Decision & Recovery Dry-run. Không tạo tiến trình giả.
        </p>
      </div>

      <div className="bg-white border border-borderSoft rounded-xl p-4 flex flex-wrap items-center gap-4">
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
        <button
          type="button"
          disabled={busy || !selectedProjectId}
          onClick={() => runStage("spam")}
          className="px-4 py-2 bg-brandBlue text-white font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50"
        >
          1. Chạy Spam Dry-run
        </button>
        <button
          type="button"
          disabled={busy || !selectedProjectId}
          onClick={() => runStage("decision")}
          className="px-4 py-2 bg-navy text-white font-medium rounded-lg hover:bg-slate-800 disabled:opacity-50"
        >
          2. Chạy Decision & Recovery Dry-run
        </button>
      </div>

      {error && (
        <div className="bg-red-50 border border-brandRed/30 text-brandRed px-4 py-3 rounded-lg text-sm">
          {error}
        </div>
      )}

      {output && (
        <div className="bg-white border border-borderSoft rounded-xl p-5">
          <h2 className="text-sm font-bold text-navy mb-2">Kết quả thực thi thực tế</h2>
          <pre className="text-xs bg-slate-50 p-3 rounded-lg overflow-x-auto">
            {JSON.stringify(output, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
