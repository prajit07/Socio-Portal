import { useEffect, useRef, useState } from 'react';
import { Search, CheckCircle2, Lock } from 'lucide-react';
import { universitiesApi } from '../api/client';

/** Search the college registry. Only real, registered colleges can be chosen (nothing can be typed in). */
export default function CollegePicker({ value, onChange }) {
  const [q, setQ] = useState('');
  const [state, setState] = useState('');
  const [district, setDistrict] = useState('');
  const [meta, setMeta] = useState({ default_state: '', states: [] });
  const [districts, setDistricts] = useState([]);
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const box = useRef(null);

  useEffect(() => {
    universitiesApi.registryMeta().then((r) => { setMeta(r.data); setState(r.data.default_state); }).catch(() => setState('all'));
  }, []);
  useEffect(() => {
    if (!state) return;
    setDistrict('');
    universitiesApi.registryDistricts(state).then((r) => setDistricts(r.data)).catch(() => setDistricts([]));
  }, [state]);

  useEffect(() => {
    if (value || !state || q.trim().length < 2) return undefined;
    const t = setTimeout(() => {
      setBusy(true);
      universitiesApi.registry({ q: q.trim(), state, district, limit: 20 })
        .then((r) => { setItems(Array.isArray(r.data) ? r.data : []); setOpen(true); })
        .catch(() => setItems([]))
        .finally(() => setBusy(false));
    }, 250);
    return () => clearTimeout(t);
  }, [q, state, district, value]);

  useEffect(() => {
    const close = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, []);

  if (value) {
    return (
      <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-sm font-bold text-emerald-800"><CheckCircle2 size={16} /> {value.name}</div>
            <div className="mt-0.5 text-xs text-emerald-700">{[value.district, value.state].filter(Boolean).join(', ')}</div>
            {value.domains?.length > 0 && <div className="mt-1 text-xs text-emerald-700">Official e-mail: {value.domains.map((d) => `@${d}`).join(', ')}</div>}
          </div>
          <button type="button" className="text-xs font-semibold text-emerald-800 underline" onClick={() => { onChange(null); setQ(''); }}>Change</button>
        </div>
      </div>
    );
  }

  return (
    <div ref={box} className="relative">
      <label className="mb-1.5 block text-sm font-semibold text-ink">Your college or university</label>
      <div className="space-y-2">
        <div className="relative">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            value={q} onChange={(e) => setQ(e.target.value)} onFocus={() => items.length && setOpen(true)}
            placeholder="Start typing the full name, e.g. RMK College of Engineering"
            className="keep-pl w-full rounded-2xl border border-slate-200 bg-[#F8F8FC] py-2.5 pl-9 pr-3 text-sm focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
        <select value={state} onChange={(e) => setState(e.target.value)} className="w-full rounded-2xl border border-slate-200 bg-[#F8F8FC] px-3 py-2 text-sm">
          {meta.states.map((x) => <option key={x.state} value={x.state}>{x.state}</option>)}
          <option value="all">All India</option>
        </select>
        <select value={district} onChange={(e) => setDistrict(e.target.value)} className="w-full rounded-2xl border border-slate-200 bg-[#F8F8FC] px-3 py-2 text-sm" aria-label="District">
          <option value="">All districts</option>
          {districts.map((d) => <option key={d} value={d}>{d}</option>)}
        </select>
        </div>
      </div>
      <p className="mt-1 text-xs text-ink-muted">Only colleges in the national registry can be chosen. Not listed? Contact the platform administrators.</p>
      {open && (
        <ul className="absolute z-20 mt-1 max-h-64 w-full overflow-y-auto rounded-2xl border border-slate-200 bg-white p-1 shadow-xl">
          {busy && <li className="px-3 py-2 text-xs text-slate-400">Searching...</li>}
          {!busy && items.length === 0 && <li className="px-3 py-2 text-xs text-slate-500">No college found. Try fewer words.</li>}
          {items.map((c) => (
            <li key={c.id}>
              <button type="button" disabled={c.claimed}
                onClick={() => { onChange(c); setOpen(false); }}
                className="flex w-full items-start justify-between gap-3 rounded-xl px-3 py-2 text-left hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50">
                <span><span className="block text-sm font-semibold text-primary-navy">{c.name}</span>
                  <span className="block text-xs text-slate-500">{[c.district, c.state, c.type].filter(Boolean).join(' · ')}</span></span>
                {c.claimed && <span className="flex shrink-0 items-center gap-1 text-[11px] font-semibold text-slate-500"><Lock size={12} /> Has a head</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
