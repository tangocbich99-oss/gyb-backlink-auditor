import { FormEvent, useEffect, useState } from "react";
import { apiClient } from "../services/api";
import type { Project } from "../types/api";

export function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [total, setTotal] = useState(0);
  const [name, setName] = useState("");
  const [targetDomain, setTargetDomain] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadProjects() {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.listProjects(1, 20);
      setProjects(data.items);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh sách project.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadProjects();
  }, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!name.trim() || !targetDomain.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      await apiClient.createProject({ name: name.trim(), target_domain: targetDomain.trim() });
      setName("");
      setTargetDomain("");
      await loadProjects();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo project.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h1 className="text-[24px] font-bold text-navy">Projects</h1>
        <p className="text-slate-600 mt-1">
          Quản lý dự án SEO theo phạm vi tách biệt (`project_id`). Tổng số dự án: {total}.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="bg-white border border-borderSoft rounded-xl p-5 grid grid-cols-1 md:grid-cols-3 gap-4 items-end"
      >
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Tên dự án</label>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="VD: Hoang Long Computer"
            className="w-full px-3 py-2 border border-borderSoft rounded-lg text-sm"
            required
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Target Domain</label>
          <input
            type="text"
            value={targetDomain}
            onChange={(e) => setTargetDomain(e.target.value)}
            placeholder="VD: hoanglongcomputer.vn"
            className="w-full px-3 py-2 border border-borderSoft rounded-lg text-sm"
            required
          />
        </div>
        <button
          type="submit"
          disabled={submitting}
          className="px-4 py-2 bg-brandBlue text-white font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50"
        >
          {submitting ? "Đang tạo..." : "Tạo Project"}
        </button>
      </form>

      {error && (
        <div className="bg-red-50 border border-brandRed/30 text-brandRed px-4 py-3 rounded-lg text-sm">
          {error}
        </div>
      )}

      <div className="bg-white border border-borderSoft rounded-xl overflow-hidden">
        <table className="w-full text-left border-collapse text-[13px]">
          <thead className="bg-navy text-white">
            <tr>
              <th className="px-4 py-3 font-semibold">Tên dự án</th>
              <th className="px-4 py-3 font-semibold">Target Domain</th>
              <th className="px-4 py-3 font-semibold">Normalized Domain</th>
              <th className="px-4 py-3 font-semibold">Trạng thái</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-borderSoft">
            {loading ? (
              <tr>
                <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                  Đang tải dữ liệu...
                </td>
              </tr>
            ) : projects.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                  Chưa có project nào. Hãy tạo project đầu tiên ở trên.
                </td>
              </tr>
            ) : (
              projects.map((p) => (
                <tr key={p.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-medium text-slate-900">{p.name}</td>
                  <td className="px-4 py-3 text-slate-700">{p.target_domain}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-600">{p.normalized_domain}</td>
                  <td className="px-4 py-3">
                    <span className="inline-flex px-2 py-0.5 rounded-full text-xs font-medium bg-green-50 text-brandGreen border border-brandGreen/20">
                      {p.status}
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
