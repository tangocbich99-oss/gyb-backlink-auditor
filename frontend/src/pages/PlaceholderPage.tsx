interface PlaceholderPageProps {
  title: string;
  phase: string;
  description: string;
}

export function PlaceholderPage({ title, phase, description }: PlaceholderPageProps) {
  return (
    <div className="space-y-4 max-w-4xl">
      <div className="flex items-center gap-3">
        <h1 className="text-[24px] font-bold text-navy">{title}</h1>
        <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-brandAmber border border-brandAmber/20">
          {phase}
        </span>
      </div>
      <div className="bg-white border border-borderSoft rounded-xl p-6 text-slate-700">
        <p>{description}</p>
        <p className="text-xs text-slate-500 mt-3">
          Phase 1 chỉ cung cấp khung điều hướng và không hiển thị số liệu giả lập.
        </p>
      </div>
    </div>
  );
}
