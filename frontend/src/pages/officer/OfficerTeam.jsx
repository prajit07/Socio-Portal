import { useCallback, useEffect, useState } from 'react';
import { Building2, UserPlus, Users, UserX, KeyRound, Copy, Check } from 'lucide-react';
import GovShell from '../../components/gov/GovShell';
import { Panel, Kpi, Pill, Empty, Skeleton, Modal, Field, inputCls, btnPrimary, btnGhost } from '../../components/gov/ui';
import { Alert } from '../../components/ui';
import { officerApi } from '../../api/client';
import { errorText } from './shared';

const LEVEL_LABEL = {
  region: 'Region', circle: 'Circle', division: 'Division', subdivision: 'Subdivision', section: 'Section',
  district: 'District', block: 'Block', village: 'Village panchayat', town_panchayat: 'Town panchayat',
};
const label = (l) => LEVEL_LABEL[l] || l;

function Credentials({ result, onClose }) {
  const [copied, setCopied] = useState(false);
  const text = `${result.email}\n${result.temp_password}`;
  return (
    <Modal title={result.name ? 'Officer created' : 'New password'} onClose={onClose}>
      <p className="text-sm text-slate-600">Share these sign-in details securely. The password is shown only once.</p>
      <div className="mt-4 space-y-1 rounded-2xl bg-[#F6F6FB] p-4 font-mono text-sm">
        {result.email && <div><span className="text-slate-400">Email </span>{result.email}</div>}
        <div><span className="text-slate-400">Password </span><b>{result.temp_password}</b></div>
      </div>
      <div className="mt-5 flex justify-end gap-2">
        <button type="button" className={btnGhost} onClick={() => { navigator.clipboard?.writeText(text); setCopied(true); }}>
          {copied ? <><Check size={13} className="inline" /> Copied</> : <><Copy size={13} className="inline" /> Copy</>}
        </button>
        <button type="button" className={btnPrimary} onClick={onClose}>Done</button>
      </div>
    </Modal>
  );
}

function AddOfficer({ office, onClose, onDone }) {
  const [f, setF] = useState({ name: '', email: '', designation: '', password: '' });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr('');
    try {
      const body = { office_id: office.id, name: f.name, email: f.email, designation: f.designation };
      if (f.password) body.password = f.password;
      const r = await officerApi.createOfficer(body);
      onDone(r.data);
    } catch (x) {
      setErr(Array.isArray(x.response?.data?.detail) ? 'Check the fields: name, a valid email and a designation are needed.' : errorText(x, 'Could not create the officer'));
    } finally { setBusy(false); }
  };
  return (
    <Modal title={`Add officer · ${office.name}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3.5">
        <p className="text-xs text-slate-500">{label(office.level)} office. The officer gets the starting permissions for this level, limited to what you hold.</p>
        {err && <Alert variant="error">{err}</Alert>}
        <Field label="Full name"><input required className={inputCls} value={f.name} onChange={set('name')} minLength={2} /></Field>
        <Field label="Email (their sign-in)"><input required type="email" className={inputCls} value={f.email} onChange={set('email')} /></Field>
        <Field label="Designation"><input required className={inputCls} value={f.designation} onChange={set('designation')} placeholder="e.g. Village Panchayat President" /></Field>
        <Field label="Password" hint="Leave empty to generate one."><input type="text" className={inputCls} value={f.password} onChange={set('password')} minLength={8} autoComplete="off" /></Field>
        <div className="flex justify-end gap-2 pt-1">
          <button type="button" className={btnGhost} onClick={onClose}>Cancel</button>
          <button type="submit" disabled={busy} className={btnPrimary}>{busy ? 'Creating…' : 'Create officer'}</button>
        </div>
      </form>
    </Modal>
  );
}

export default function OfficerTeam() {
  const [tab, setTab] = useState('overview');
  const [summary, setSummary] = useState(null);
  const [offices, setOffices] = useState({ items: [], total: 0 });
  const [officers, setOfficers] = useState({ items: [], total: 0 });
  const [q, setQ] = useState('');
  const [level, setLevel] = useState('');
  const [vacant, setVacant] = useState(false);
  const [page, setPage] = useState(0);
  const [adding, setAdding] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const LIMIT = 30;

  const loadSummary = useCallback(() => officerApi.teamSummary().then((r) => setSummary(r.data)).catch((e) => setError(errorText(e, 'Could not load your team'))), []);
  useEffect(() => { loadSummary(); }, [loadSummary]);

  useEffect(() => {
    const t = setTimeout(() => {
      if (tab === 'offices') {
        officerApi.teamOffices({ q: q || undefined, level: level || undefined, only_vacant: vacant || undefined, skip: page * LIMIT, limit: LIMIT })
          .then((r) => setOffices(r.data)).catch((e) => setError(errorText(e)));
      } else if (tab === 'officers') {
        officerApi.teamOfficers({ q: q || undefined, skip: page * LIMIT, limit: LIMIT }).then((r) => setOfficers(r.data)).catch((e) => setError(errorText(e)));
      }
    }, 250);
    return () => clearTimeout(t);
  }, [tab, q, level, vacant, page]);

  const act = async (fn) => { setError(''); try { await fn(); } catch (e) { setError(errorText(e)); } };

  const tabs = [{ key: 'overview', label: 'Overview' }, { key: 'offices', label: 'Offices', count: summary ? summary.levels.reduce((n, l) => n + l.offices, 0) : undefined }, { key: 'officers', label: 'Officers' }];
  const total = (k) => (summary?.levels || []).reduce((n, l) => n + l[k], 0);
  const pages = (n) => Math.max(1, Math.ceil(n / LIMIT));
  const changeTab = (t) => { setTab(t); setPage(0); setQ(''); };
  const reload = () => { officerApi.teamOffices({ skip: page * LIMIT, limit: LIMIT, q: q || undefined, level: level || undefined, only_vacant: vacant || undefined }).then((r) => setOffices(r.data)); officerApi.teamOfficers({ skip: page * LIMIT, limit: LIMIT, q: q || undefined }).then((r) => setOfficers(r.data)); loadSummary(); };

  return (
    <GovShell title="Team" subtitle="Create the officers below you · each level can only create the levels under it" tabs={tabs} tab={tab} onTab={changeTab}>
      {error && <Alert variant="error">{error}</Alert>}
      {!summary && !error && <div className="grid gap-4 sm:grid-cols-3"><Skeleton className="h-24" /><Skeleton className="h-24" /><Skeleton className="h-24" /></div>}
      {summary && tab === 'overview' && (
        <div className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-3">
            <Kpi label="Offices below you" value={total('offices')} Icon={Building2} tone="violet" />
            <Kpi label="Active officers" value={total('officers')} Icon={Users} tone="green" />
            <Kpi label="Staff on rosters" value={total('employees')} Icon={Users} tone="orange" />
          </div>
          <Panel title="By level" scroll={420}>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {summary.levels.map((l) => (
                <button key={l.level} type="button" onClick={() => { setLevel(l.level); changeTab('offices'); }} className="cursor-pointer rounded-2xl bg-[#F6F6FB] p-4 text-left transition hover:bg-[#EDEDF7]">
                  <div className="text-sm font-extrabold">{label(l.level)}</div>
                  <div className="mt-1 text-xs text-slate-500">{l.offices} offices · {l.officers} officers · {l.employees} staff</div>
                  {l.offices > l.officers && <div className="mt-2"><Pill tone="orange">{l.offices - l.officers} without an officer</Pill></div>}
                </button>
              ))}
              {summary.levels.length === 0 && <Empty>No offices below yours.</Empty>}
            </div>
          </Panel>
        </div>
      )}

      {tab !== 'overview' && (
        <Panel
          title={tab === 'offices' ? 'Offices below you' : 'Officers below you'}
          action={<span className="text-xs text-slate-400">{tab === 'offices' ? offices.total : officers.total} total</span>}
          pad={false}
        >
          <div className="flex flex-wrap items-center gap-2 px-6 pb-3 pt-4">
            <input value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} placeholder="Search by name or code" className={`${inputCls} max-w-xs`} />
            {tab === 'offices' && (
              <>
                <select value={level} onChange={(e) => { setLevel(e.target.value); setPage(0); }} className={`${inputCls} max-w-[180px]`}>
                  <option value="">All levels</option>
                  {(summary?.levels || []).map((l) => <option key={l.level} value={l.level}>{label(l.level)}</option>)}
                </select>
                <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-slate-600">
                  <input type="checkbox" checked={vacant} onChange={(e) => { setVacant(e.target.checked); setPage(0); }} /> Without an officer
                </label>
              </>
            )}
          </div>
          <div className="max-h-[calc(100vh-420px)] min-h-[200px] overflow-auto px-6 pb-4">
            {tab === 'offices' && (
              <table className="w-full min-w-[640px] text-sm">
                <thead className="sticky top-0 bg-white text-left text-[11px] font-bold uppercase tracking-wide text-slate-400">
                  <tr><th className="py-2">Office</th><th>Level</th><th>Officers</th><th>Staff</th><th /></tr>
                </thead>
                <tbody>
                  {offices.items.map((o) => (
                    <tr key={o.id} className="border-t border-slate-100">
                      <td className="py-3 font-bold">{o.name}<div className="text-[11px] font-normal text-slate-400">{o.code}</div></td>
                      <td><Pill tone="violet">{label(o.level)}</Pill></td>
                      <td>{o.officers === 0 ? <Pill tone="orange">none</Pill> : o.officers}</td>
                      <td>{o.employees}</td>
                      <td className="text-right"><button type="button" className={btnGhost} onClick={() => setAdding(o)}><UserPlus size={13} className="mr-1 inline" />Add officer</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {tab === 'officers' && (
              <table className="w-full min-w-[700px] text-sm">
                <thead className="sticky top-0 bg-white text-left text-[11px] font-bold uppercase tracking-wide text-slate-400">
                  <tr><th className="py-2">Officer</th><th>Office</th><th>Status</th><th /></tr>
                </thead>
                <tbody>
                  {officers.items.map((o) => (
                    <tr key={o.id} className="border-t border-slate-100">
                      <td className="py-3 font-bold">{o.name}<div className="text-[11px] font-normal text-slate-400">{o.designation} · {o.email}</div></td>
                      <td>{o.office.name}<div className="text-[11px] text-slate-400">{label(o.office.level)}</div></td>
                      <td><Pill tone={o.active ? 'green' : 'rose'}>{o.active ? 'Active' : 'Switched off'}</Pill></td>
                      <td className="space-x-2 whitespace-nowrap text-right">
                        <button type="button" className={btnGhost} title="Reset password" onClick={() => act(async () => { const r = await officerApi.resetOfficerPassword(o.id); setResult({ email: o.email, temp_password: r.data.temp_password }); })}><KeyRound size={13} className="inline" /></button>
                        <button type="button" className={btnGhost} onClick={() => act(() => officerApi.updateOfficer(o.id, { active: !o.active }).then(reload))}>
                          {o.active ? <><UserX size={13} className="mr-1 inline" />Switch off</> : 'Switch on'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {((tab === 'offices' && offices.items.length === 0) || (tab === 'officers' && officers.items.length === 0)) && <Empty>Nothing matches.</Empty>}
          </div>
          <div className="flex items-center justify-between border-t border-slate-100 px-6 py-3 text-xs text-slate-500">
            <span>Page {page + 1} of {pages(tab === 'offices' ? offices.total : officers.total)}</span>
            <span className="space-x-2">
              <button type="button" className={btnGhost} disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
              <button type="button" className={btnGhost} disabled={page + 1 >= pages(tab === 'offices' ? offices.total : officers.total)} onClick={() => setPage(page + 1)}>Next</button>
            </span>
          </div>
        </Panel>
      )}

      {adding && <AddOfficer office={adding} onClose={() => setAdding(null)} onDone={(r) => { setAdding(null); setResult(r); reload(); }} />}
      {result && <Credentials result={result} onClose={() => setResult(null)} />}
    </GovShell>
  );
}
