export function StatCard({ label, value, sub, icon, accent = 'primary', className = '' }) {
  const iconBgs = {
    primary: 'bg-blue-50 text-[#2B62F6]',
    success: 'bg-emerald-50 text-[#138808]',
    warning: 'bg-orange-50 text-[#EA580C]',
    danger: 'bg-rose-50 text-rose-600',
    cyan: 'bg-cyan-50 text-cyan-600',
    navy: 'bg-slate-100 text-[#0B2545]',
  };
  return (
    <div className={`bg-white border border-slate-100 rounded-3xl p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)] flex items-start justify-between gap-3 ${className}`}>
      <div className="min-w-0">
        <div className="text-xs font-semibold text-slate-500">{label}</div>
        <div className="mt-1.5 text-2xl sm:text-3xl font-extrabold text-slate-900 leading-none">{value}</div>
        {sub && <div className="mt-1.5 text-[11px] text-slate-400">{sub}</div>}
      </div>
      {icon && (
        <div className={`h-10 w-10 shrink-0 rounded-2xl flex items-center justify-center ${iconBgs[accent] || iconBgs.primary}`}>
          {icon}
        </div>
      )}
    </div>
  );
}

export default StatCard;
