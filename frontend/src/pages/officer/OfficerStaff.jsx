import { useCallback, useEffect, useState } from 'react';
import { HardHat, UserPlus, Users } from 'lucide-react';
import GovShell from '../../components/gov/GovShell';
import { Panel, Kpi, Pill, Empty, Skeleton, Modal, Field, inputCls, btnPrimary, btnGhost, BarRow } from '../../components/gov/ui';
import { CHART } from '../../components/gov/theme';
import { Alert } from '../../components/ui';
import { officerApi } from '../../api/client';
import { useOfficer } from '../../lib/useOfficer';
import { errorText } from './shared';

function AddEmployee({ types, onClose, onDone }) {
  const [f, setF] = useState({ name: '', employee_type: types[0] || '', employee_code: '', phone: '', notes: '' });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr('');
    try { await officerApi.createEmployee(f); onDone(); } catch (x) { setErr(errorText(x, 'Check the details and try again')); } finally { setBusy(false); }
  };
  return (
    <Modal title="Add staff member" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3.5">
        {err && <Alert variant="error">{err}</Alert>}
        <Field label="Full name"><input required minLength={2} className={inputCls} value={f.name} onChange={set('name')} /></Field>
        <Field label="Type of work">
          <select className={inputCls} value={f.employee_type} onChange={set('employee_type')}>{types.map((t) => <option key={t}>{t}</option>)}</select>
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Staff ID (optional)"><input className={inputCls} value={f.employee_code} onChange={set('employee_code')} /></Field>
          <Field label="Phone (optional)"><input className={inputCls} value={f.phone} onChange={set('phone')} inputMode="tel" /></Field>
        </div>
        <Field label="Notes (optional)"><input className={inputCls} value={f.notes} onChange={set('notes')} placeholder="e.g. Ward 3 street sweeping" /></Field>
        <div className="flex justify-end gap-2 pt-1">
          <button type="button" className={btnGhost} onClick={onClose}>Cancel</button>
          <button type="submit" disabled={busy} className={btnPrimary}>{busy ? 'Saving…' : 'Add staff member'}</button>
        </div>
      </form>
    </Modal>
  );
}

export default function OfficerStaff() {
  const { officer } = useOfficer();
  const canEdit = officer?.permissions?.includes('MANAGE_EMPLOYEES');
  const [types, setTypes] = useState([]);
  const [data, setData] = useState(null);
  const [typeFilter, setTypeFilter] = useState('');
  const [q, setQ] = useState('');
  const [showInactive, setShowInactive] = useState(false);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(() => {
    officerApi.employees({ type: typeFilter || undefined, q: q || undefined, include_inactive: showInactive || undefined, limit: 200 })
      .then((r) => setData(r.data)).catch((e) => setError(errorText(e, 'Could not load staff')));
  }, [typeFilter, q, showInactive]);

  useEffect(() => { officerApi.employeeTypes().then((r) => setTypes(r.data.types)).catch(() => {}); }, []);
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);

  const toggle = async (e) => {
    try { await officerApi.updateEmployee(e.id, { active: !e.active }); load(); } catch (x) { setError(errorText(x)); }
  };
  const tabs = [{ key: '', label: 'All', count: data?.total }, ...types.filter((t) => data?.by_type?.[t] || t === typeFilter).map((t) => ({ key: t, label: t, count: data?.by_type?.[t] }))];
  const maxType = Math.max(1, ...Object.values(data?.by_type || {}));

  return (
    <GovShell
      title="Staff" subtitle={canEdit ? 'Your office’s field staff by type of work' : 'Staff rosters of the offices below you (read only)'}
      tabs={tabs.length > 1 ? tabs : undefined} tab={typeFilter} onTab={setTypeFilter}
      actions={canEdit && <button type="button" className={btnPrimary} onClick={() => setAdding(true)}><UserPlus size={14} className="mr-1.5 inline" />Add staff</button>}
    >
      {error && <Alert variant="error">{error}</Alert>}
      {!data && !error && <div className="grid gap-4 sm:grid-cols-3"><Skeleton className="h-24" /><Skeleton className="h-24" /><Skeleton className="h-24" /></div>}
      {data && (
        <div className="grid gap-5 xl:grid-cols-3">
          <Panel title="Roster" className="xl:col-span-2" pad={false}
            action={<label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-slate-500"><input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} /> Show inactive</label>}>
            <div className="px-6 pb-3 pt-4"><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name or staff ID" className={`${inputCls} max-w-xs`} /></div>
            <div className="max-h-[calc(100vh-380px)] min-h-[200px] overflow-auto px-6 pb-5">
              <table className="w-full min-w-[560px] text-sm">
                <thead className="sticky top-0 bg-white text-left text-[11px] font-bold uppercase tracking-wide text-slate-400">
                  <tr><th className="py-2">Name</th><th>Work</th>{!canEdit && <th>Office</th>}<th>Phone</th><th>Open jobs</th><th /></tr>
                </thead>
                <tbody>
                  {data.items.map((e) => (
                    <tr key={e.id} className={`border-t border-slate-100 ${e.active ? '' : 'opacity-50'}`}>
                      <td className="py-3 font-bold">{e.name}<div className="text-[11px] font-normal text-slate-400">{e.employee_code || ''}{e.notes ? ` ${e.notes}` : ''}</div></td>
                      <td><Pill tone="violet">{e.type}</Pill></td>
                      {!canEdit && <td className="text-xs">{e.office?.name}</td>}
                      <td className="text-xs">{e.phone || '-'}</td>
                      <td>{e.open_complaints ? <Pill tone="orange">{e.open_complaints}</Pill> : <span className="text-xs text-slate-400">0</span>}</td>
                      <td className="text-right">{canEdit && <button type="button" className={btnGhost} onClick={() => toggle(e)}>{e.active ? 'Remove' : 'Restore'}</button>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {data.items.length === 0 && <Empty>{canEdit ? 'No staff yet. Use “Add staff” to register your sweepers, water managers and others.' : 'No staff registered below you yet.'}</Empty>}
            </div>
          </Panel>
          <div className="space-y-5">
            <Kpi label="Active staff" value={data.total} Icon={Users} tone="green" />
            <Panel title="By type of work" scroll={320}>
              <div className="space-y-3">
                {Object.entries(data.by_type).sort((a, b) => b[1] - a[1]).map(([t, n], i) => <BarRow key={t} label={t} value={n} max={maxType} color={CHART[i % CHART.length]} />)}
                {Object.keys(data.by_type).length === 0 && <Empty><HardHat className="mx-auto mb-2" size={22} />Nothing to chart yet.</Empty>}
              </div>
            </Panel>
          </div>
        </div>
      )}
      {adding && <AddEmployee types={types} onClose={() => setAdding(false)} onDone={() => { setAdding(false); load(); }} />}
    </GovShell>
  );
}
