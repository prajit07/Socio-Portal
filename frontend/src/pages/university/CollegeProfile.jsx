import { useEffect, useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { Panel, Field, inputCls, btnPrimary, btnGhost } from '../../components/gov/ui';
import { Alert } from '../../components/ui';
import { universitiesApi } from '../../api/client';

const err = (e, d) => { const x = e?.response?.data?.detail; return typeof x === 'string' ? x : d; };

/** The college head says which university the college belongs to and what each department works on. */
export default function CollegeProfile({ college }) {
  const [parent, setParent] = useState(null);
  const [deps, setDeps] = useState([]);
  const [q, setQ] = useState('');
  const [hits, setHits] = useState([]);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    universitiesApi.profile(college.id).then((r) => {
      setParent(r.data.parent);
      setDeps(r.data.departments.map((d) => ({ name: d.name, areas: (d.research_areas || []).join(', ') })));
    }).catch((e) => setError(err(e, 'Could not load the profile')));
  }, [college.id]);

  useEffect(() => {
    if (q.trim().length < 3) { setHits([]); return undefined; }
    const t = setTimeout(() => universitiesApi.registry({ q, kind: 'university', limit: 6 }).then((r) => setHits(r.data)).catch(() => {}), 250);
    return () => clearTimeout(t);
  }, [q]);

  const setDep = (i, k, v) => setDeps(deps.map((d, j) => (j === i ? { ...d, [k]: v } : d)));
  const save = async () => {
    setBusy(true); setError(''); setMsg('');
    try {
      await universitiesApi.saveProfile(college.id, {
        parent_id: parent ? parent.id : '',
        departments: deps.filter((d) => d.name.trim()).map((d) => ({ name: d.name, research_areas: d.areas.split(',').map((a) => a.trim()).filter(Boolean) })),
      });
      setMsg('Saved. Problems are now matched to your departments.');
    } catch (e) { setError(err(e, 'Could not save')); } finally { setBusy(false); }
  };

  return (
    <Panel title="College profile">
      <p className="mb-4 text-sm text-slate-500">Problems reach your college when a department or research area fits. Without this, you only hear about problems that are sent to every college.</p>
      {error && <Alert variant="error" className="mb-3">{error}</Alert>}
      {msg && <Alert variant="success" className="mb-3">{msg}</Alert>}

      <Field label="Affiliating university" hint="For example Anna University. Pick it from the list.">
        {parent ? (
          <div className="flex items-center justify-between rounded-2xl bg-[#F6F6FB] px-4 py-2.5 text-sm font-bold">{parent.name}
            <button type="button" className="text-xs font-bold text-rose-500" onClick={() => setParent(null)}>Change</button></div>
        ) : (
          <div className="relative">
            <input className={inputCls} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search a university" />
            {hits.length > 0 && (
              <div className="absolute z-10 mt-1 w-full overflow-hidden rounded-2xl bg-white shadow-lg ring-1 ring-slate-100">
                {hits.filter((h) => h.id !== college.id).map((h) => (
                  <button key={h.id} type="button" className="block w-full px-4 py-2 text-left text-sm hover:bg-[#F3F3F8]" onClick={() => { setParent({ id: h.id, name: h.name }); setQ(''); setHits([]); }}>
                    {h.name}<span className="ml-2 text-xs text-slate-400">{h.district}</span></button>
                ))}
              </div>
            )}
          </div>
        )}
      </Field>

      <div className="mt-5 mb-2 flex items-center justify-between">
        <div className="text-sm font-extrabold">Departments and research areas</div>
        <button type="button" className={btnGhost} onClick={() => setDeps([...deps, { name: '', areas: '' }])}><Plus size={13} className="mr-1 inline" />Add department</button>
      </div>
      {deps.length === 0 && <p className="text-sm text-slate-400">No departments yet.</p>}
      <div className="space-y-2.5">
        {deps.map((d, i) => (
          <div key={i} className="grid gap-2 sm:grid-cols-[1fr_2fr_auto]">
            <input className={inputCls} placeholder="Department, e.g. Civil Engineering" value={d.name} onChange={(e) => setDep(i, 'name', e.target.value)} />
            <input className={inputCls} placeholder="Research areas, separated by commas" value={d.areas} onChange={(e) => setDep(i, 'areas', e.target.value)} />
            <button type="button" aria-label="Remove department" className="rounded-full p-2 text-rose-500 hover:bg-rose-50" onClick={() => setDeps(deps.filter((_, j) => j !== i))}><Trash2 size={15} /></button>
          </div>
        ))}
      </div>
      <div className="mt-5 flex justify-end"><button type="button" className={btnPrimary} disabled={busy} onClick={save}>{busy ? 'Saving…' : 'Save profile'}</button></div>
    </Panel>
  );
}
