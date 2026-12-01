import { FormEvent, useState } from "react";
import { X } from "lucide-react";
import { apiClient } from "../services/api";
import { useProject } from "../stores/ProjectContext";

interface CreateProjectModalProps {
  open: boolean;
  onClose: () => void;
}

export function CreateProjectModal({ open, onClose }: CreateProjectModalProps) {
  const { refreshProjects } = useProject();
  const [name, setName] = useState("");
  const [targetDomain, setTargetDomain] = useState("");
  const [industry, setIndustry] = useState("");
  const [partnerDomains, setPartnerDomains] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!name.trim() || !targetDomain.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const partners = partnerDomains
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const created = await apiClient.createProject({
        name: name.trim(),
        target_domain: targetDomain.trim(),
        context:
          industry.trim() || partners.length > 0
            ? {
                industry: industry.trim() || undefined,
                partner_domains: partners.length > 0 ? partners : undefined,
              }
            : undefined,
      });
      await refreshProjects(created.id);
      setName("");
      setTargetDomain("");
      setIndustry("");
      setPartnerDomains("");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo project.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="bg-white rounded-xl border border-borderSoft shadow-xl w-full max-w-lg overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 bg-navy text-white">
          <h2 className="text-base font-bold">Tạo Project Mới</h2>
          <button type="button" onClick={onClose} className="text-slate-300 hover:text-white">
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Tên dự án *</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="VD: Hoàng Long Computer"
              className="w-full px-3 py-2 border border-borderSoft rounded-lg text-sm"
              required
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Target Domain *</label>
            <input
              type="text"
              value={targetDomain}
              onChange={(e) => setTargetDomain(e.target.value)}
              placeholder="VD: hoanglongcomputer.vn"
              className="w-full px-3 py-2 border border-borderSoft rounded-lg text-sm"
              required
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Ngành nghề (tùy chọn)</label>
            <input
              type="text"
              value={industry}
              onChange={(e) => setIndustry(e.target.value)}
              placeholder="VD: PC Gaming, Linh kiện máy tính"
              className="w-full px-3 py-2 border border-borderSoft rounded-lg text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Partner Domains (cách nhau bởi dấu phẩy, tùy chọn)
            </label>
            <input
              type="text"
              value={partnerDomains}
              onChange={(e) => setPartnerDomains(e.target.value)}
              placeholder="VD: vnreview.vn, genk.vn"
              className="w-full px-3 py-2 border border-borderSoft rounded-lg text-sm"
            />
          </div>

          {error && (
            <div className="bg-red-50 border border-brandRed/30 text-brandRed px-3 py-2 rounded-lg text-xs">
              {error}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 border border-borderSoft rounded-lg text-sm text-slate-700 hover:bg-slate-50"
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 bg-brandBlue text-white text-sm font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50"
            >
              {submitting ? "Đang tạo..." : "Tạo Project"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
