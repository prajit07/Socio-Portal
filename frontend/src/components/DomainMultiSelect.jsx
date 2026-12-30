import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Plus, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { DOMAIN_OPTIONS } from '../constants/domains';
import { industriesApi } from '../api/client';

const same = (a, b) => a.toLowerCase() === b.toLowerCase();

/**
 * Pick expertise domains from a dropdown, or type your own and press Enter.
 * Chosen domains show as chips. Typed ones are saved with the profile and offered to everyone afterwards.
 */
export default function DomainMultiSelect({ selected = [], onChange }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState('');
  const [others, setOthers] = useState([]); // domains other people typed in
  const box = useRef(null);

  useEffect(() => { industriesApi.domains().then((r) => setOthers(r.data || [])).catch(() => {}); }, []);
  useEffect(() => {
    const close = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, []);

  const options = useMemo(() => {
    const all = [...DOMAIN_OPTIONS];
    others.forEach((o) => { if (!all.some((x) => same(x, o))) all.push(o); });
    selected.forEach((o) => { if (!all.some((x) => same(x, o))) all.push(o); });
    return all;
  }, [others, selected]);

  const text = q.trim();
  const shown = options.filter((o) => !text || o.toLowerCase().includes(text.toLowerCase()));
  const canAdd = text && !options.some((o) => same(o, text));
  const has = (o) => selected.some((x) => same(x, o));
  const toggle = (o) => onChange(has(o) ? selected.filter((x) => !same(x, o)) : [...selected, o]);
  const addTyped = () => { if (!text) return; if (!has(text)) onChange([...selected, text.slice(0, 60)]); setQ(''); };

  return (
    <div ref={box} className="relative">
      <div
        className="flex min-h-[2.75rem] w-full cursor-text flex-wrap items-center gap-1.5 border-b-[1.5px] border-line py-1.5"
        onClick={() => setOpen(true)}
      >
        {selected.map((o) => (
          <span key={o} className="inline-flex items-center gap-1 rounded-full bg-bg-soft px-2.5 py-1 text-xs font-semibold text-primary-navy">
            {t(o)}
            <button type="button" aria-label={`Remove ${o}`} onClick={(e) => { e.stopPropagation(); toggle(o); }} className="rounded-full text-ink-muted hover:text-ink"><X size={12} /></button>
          </span>
        ))}
        <input
          value={q}
          onChange={(e) => { setQ(e.target.value); setOpen(true); }}
          onFocus={() => setOpen(true)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') { e.preventDefault(); addTyped(); }
            if (e.key === 'Backspace' && !q && selected.length) toggle(selected[selected.length - 1]);
          }}
          placeholder={selected.length ? '' : t('Choose or type your own, then press Enter')}
          className="min-w-[8rem] flex-1 bg-transparent text-sm focus:outline-none"
          aria-label={t('Domain Expertise')}
        />
        <ChevronDown size={16} className={`text-ink-muted transition ${open ? 'rotate-180' : ''}`} />
      </div>

      {open && (
        <ul className="absolute z-30 mt-1 max-h-64 w-full overflow-y-auto rounded-2xl border border-line bg-white p-1 shadow-xl">
          {canAdd && (
            <li>
              <button type="button" onClick={addTyped} className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-sm font-semibold text-primary hover:bg-bg-soft">
                <Plus size={14} /> {t('Add')} “{text}”
              </button>
            </li>
          )}
          {shown.map((o) => (
            <li key={o}>
              <button type="button" onClick={() => toggle(o)} className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-sm hover:bg-bg-soft">
                <span className={`flex h-4 w-4 flex-none items-center justify-center rounded border ${has(o) ? 'border-primary bg-primary text-white' : 'border-line'}`}>{has(o) && <Check size={11} />}</span>
                <span className="truncate">{t(o)}</span>
              </button>
            </li>
          ))}
          {!shown.length && !canAdd && <li className="px-3 py-2 text-sm text-ink-muted">{t('No match')}</li>}
        </ul>
      )}
    </div>
  );
}
