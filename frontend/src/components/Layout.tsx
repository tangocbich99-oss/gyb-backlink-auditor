import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { BookOpen, Database, FileSpreadsheet, LayoutDashboard, Link2, Plus, Settings } from "lucide-react";
import { useProject } from "../stores/ProjectContext";
import { CreateProjectModal } from "./CreateProjectModal";

const NAV_ITEMS = [
  { to: "/", label: "Overview & Audit", icon: LayoutDashboard },
  { to: "/data-sources", label: "Data Sources", icon: Database },
  { to: "/backlinks", label: "Backlink Workbench", icon: Link2 },
  { to: "/reports", label: "Reports & Export", icon: FileSpreadsheet },
  { to: "/guide", label: "Hướng dẫn sử dụng", icon: BookOpen },
  { to: "/settings", label: "Settings & Rules", icon: Settings },
];

export function Layout() {
  const { projects, selectedProjectId, setSelectedProjectId } = useProject();
  const [modalOpen, setModalOpen] = useState(false);

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="w-[232px] shrink-0 bg-navy text-slate-100 flex flex-col border-r border-slate-800">
        <div className="px-5 py-4 border-b border-slate-700/60">
          <div className="text-base font-bold tracking-tight text-white">GYB Backlink Auditor</div>
          <div className="text-[11px] text-slate-300 mt-0.5">V1.0 · Rule-First Workspace</div>
        </div>

        <div className="px-3 py-3 border-b border-slate-700/60 space-y-2">
          <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Project hiện tại
          </label>
          <select
            value={selectedProjectId}
            onChange={(e) => setSelectedProjectId(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-xs text-white"
          >
            {projects.length === 0 && <option value="">Chưa có project</option>}
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.normalized_domain})
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="w-full flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg bg-brandBlue hover:bg-blue-700 text-white text-xs font-medium transition-colors"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Tạo Project</span>
          </button>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-2.5 px-3 py-2 rounded-lg text-[13px] font-medium transition-colors ${
                  isActive
                    ? "bg-brandBlue text-white"
                    : "text-slate-200 hover:bg-white/10 hover:text-white"
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </aside>

      <main className="flex-1 min-w-0 p-6">
        <Outlet />
      </main>

      <CreateProjectModal open={modalOpen} onClose={() => setModalOpen(false)} />
    </div>
  );
}
