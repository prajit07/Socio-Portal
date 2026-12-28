import { useEffect } from 'react';
import { TILE } from './theme';

/** White rounded card. `scroll` limits the body height and scrolls it. */
export function Panel({ title, action, children, className = '', scroll, pad = true }) {
  return (
    <section className={`flex min-h-0 flex-col rounded-3xl bg-white shadow-[0_1px_3px_rgba(29,35,51,0.06)] ${className}`}>
      {(title || action) && (
        <div className="flex items-center justify-between gap-3 px-6 pt-5">
          <h2 className="text-[15px] font-extrabold">{title}</h2>
          {action}
        </div>
      )}
      <div className={`${pad ? 'px-6 pb-5 pt-4' : ''} ${scroll ? 'overflow-y-auto' : ''}`} style={scroll ? { maxHeight: scroll } : undefined}>
        {children}
      </div>
    </section>
  );
}

/** A KPI tile: pastel icon square, big number. */
export function Kpi({ label, value, sub, Icon, tone = 'violet' }) {
  return (
    <div className="flex items-center gap-4 rounded-3xl bg-white p-5 shadow-[0_1px_3px_rgba(29,35,51,0.06)]">
      <span className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${TILE[tone]}`}>{Icon && <Icon size={21} />}</span>
      <div className="min-w-0">
        <div className="truncate text-xs font-semibold text-slate-500">{label}</div>
        <div className="text-2xl font-extrabold leading-tight">{value}</div>
        {sub && <div className="truncate text-[11px] text-slate-400">{sub}</div>}
      </div>
    </div>
  );
}

export function Pill({ children, tone = 'violet' }) {
  return <span className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-[11px] font-bold ${TILE[tone]}`}>{children}</span>;
}

export function BarRow({ label, value, max, color, right }) {
  return (
    <div className="flex items-center gap-3">
      <span className="w-36 shrink-0 truncate text-xs font-semibold text-slate-600 capitalize">{label}</span>
      <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-100">
        <div className="h-full rounded-full" style={{ width: `${Math.max(3, (value / Math.max(1, max)) * 100)}%`, backgroundColor: color }} />
      </div>
      <span className="w-10 text-right text-xs font-extrabold">{right ?? value}</span>
    </div>
  );
}

export function Empty({ children }) {
  return <div className="py-10 text-center text-sm text-slate-400">{children}</div>;
}

export function Skeleton({ className = '' }) {
  return <div className={`animate-pulse rounded-3xl bg-white/80 ${className}`} />;
}

export const chartTip = { borderRadius: 14, border: 'none', boxShadow: '0 6px 24px rgba(29,35,51,0.15)', fontSize: 12 };

/** Centered dialog. Closes on the backdrop and on Escape. */
export function Modal({ title, onClose, children, wide = false }) {
  useEffect(() => {
    const h = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-[90] flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div className="absolute inset-0 bg-[#1D2333]/50" onClick={onClose} />
      <div className={`relative max-h-[90vh] w-full overflow-y-auto rounded-3xl bg-white p-6 shadow-xl ${wide ? 'max-w-2xl' : 'max-w-md'}`}>
        <div className="mb-4 flex items-start justify-between gap-3">
          <h2 className="text-lg font-extrabold">{title}</h2>
          <button type="button" onClick={onClose} className="cursor-pointer rounded-full p-1 text-slate-400 hover:bg-slate-100" aria-label="Close">✕</button>
        </div>
        {children}
      </div>
    </div>
  );
}

export const Field = ({ label, children, hint }) => (
  <label className="block">
    <span className="mb-1 block text-xs font-bold text-slate-600">{label}</span>
    {children}
    {hint && <span className="mt-1 block text-[11px] text-slate-400">{hint}</span>}
  </label>
);

export const inputCls = 'w-full rounded-xl border border-slate-200 bg-[#F6F6FB] px-3.5 py-2.5 text-sm outline-none focus:border-[#7DB4FF] focus:bg-white focus:ring-2 focus:ring-[#7DB4FF]/40';
export const btnPrimary = 'cursor-pointer rounded-full bg-[#1D2333] px-5 py-2.5 text-sm font-bold text-white transition hover:bg-black disabled:cursor-not-allowed disabled:opacity-50';
export const btnGhost = 'cursor-pointer rounded-full bg-white px-4 py-2 text-xs font-bold text-[#1D2333] shadow-sm transition hover:bg-slate-50';

/** Pill-shaped tab bar for use inside a page (the shell has its own for page-level tabs). */
export function Tabs({ tabs, tab, onTab, className = '' }) {
  return (
    <div className={`flex max-w-full gap-1 overflow-x-auto rounded-full bg-white p-1 shadow-sm ${className}`} role="tablist">
      {tabs.map((t) => (
        <button
          key={t.key} role="tab" type="button" aria-selected={tab === t.key} onClick={() => onTab(t.key)}
          className={`flex shrink-0 cursor-pointer items-center gap-2 rounded-full px-4 py-2 text-[13px] font-bold transition-colors ${tab === t.key ? 'bg-[#1D2333] text-white' : 'text-slate-500 hover:text-[#1D2333]'}`}
        >
          {t.label}
          {t.count != null && <span className={`rounded-full px-1.5 text-[11px] ${tab === t.key ? 'bg-white/20' : 'bg-slate-100'}`}>{t.count}</span>}
        </button>
      ))}
    </div>
  );
}
