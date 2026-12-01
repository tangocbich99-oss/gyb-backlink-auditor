import { useState } from "react";
import { Link } from "react-router-dom";
import { HelpCircle } from "lucide-react";

interface HelpTooltipProps {
  title: string;
  description: string;
  guideHash?: string;
}

export function HelpTooltip({ title, description, guideHash }: HelpTooltipProps) {
  const [open, setOpen] = useState(false);

  return (
    <div
      className="relative inline-flex items-center"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        aria-label={`Giải thích ${title}`}
        onClick={(e) => {
          e.stopPropagation();
          setOpen((v) => !v);
        }}
        className="text-slate-400 hover:text-brandBlue transition-colors focus:outline-none"
      >
        <HelpCircle className="w-3.5 h-3.5" />
      </button>

      {open && (
        <div className="absolute right-0 top-6 z-40 w-72 bg-white border border-borderSoft rounded-xl shadow-lg p-3.5 text-left">
          <div className="text-xs font-bold text-navy mb-1">{title}</div>
          <p className="text-[11px] leading-relaxed text-slate-600">{description}</p>
          <div className="mt-2 pt-2 border-t border-borderSoft">
            <Link
              to={guideHash ? `/guide#${guideHash}` : "/guide"}
              className="text-[11px] font-semibold text-brandBlue hover:underline uppercase tracking-wide"
            >
              Xem chi tiết →
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
