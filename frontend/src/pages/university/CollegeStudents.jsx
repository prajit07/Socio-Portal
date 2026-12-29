import { useCallback, useEffect, useState } from 'react';
import { GraduationCap, Upload, UserPlus } from 'lucide-react';
import { Panel, Kpi, Pill, Empty, Skeleton, Modal, Field, inputCls, btnPrimary, btnGhost } from '../../components/gov/ui';
import { Alert } from '../../components/ui';
import { universitiesApi } from '../../api/client';
import CredentialsDialog from './CredentialsDialog';

const err = (e, d) => { const x = e?.response?.data?.detail; return typeof x === 'string' ? x : d; };

function AddStudent({ college, onClose, onDone }) {
  const [f, setF] = useState({ name: '', email: '', department: '', roll_number: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError('');
    try { const r = await universitiesApi.addStudent(college.id, f); onDone(r.data); } catch (x) { setError(err(x, 'Check the details and try again')); } finally { setBusy(false); }
  };
  return (
    <Modal title="Add a student" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3.5">
        {error && <Alert variant="error">{error}</Alert>}
        <Field label="Full name"><input required className={inputCls} value={f.name} onChange={set('name')} /></Field>
        <Field label="E-mail" hint="The student signs in with this address."><input required type="email" className={inputCls} value={f.email} onChange={set('email')} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Department"><input required className={inputCls} value={f.department} onChange={set('department')} /></Field>
          <Field label="Roll number"><input required className={inputCls} value={f.roll_number} onChange={set('roll_number')} /></Field>
        </div>
        <div className="flex justify-end gap-2 pt-1">
          <button type="button" className={btnGhost} onClick={onClose}>Cancel</button>
          <button type="submit" disabled={busy} className={btnPrimary}>{busy ? 'Creating…' : 'Create student account'}</button>
        </div>
      </form>
    </Modal>
  );
}

function Bulk({ college, onClose, onDone }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const parse = () => text.split('\n').map((l) => l.trim()).filter(Boolean)
    .map((l) => l.split(',').map((x) => x.trim()))
    .filter((c) => c.length >= 4 && c[1].includes('@'))
    .map(([name, email, department, roll_number]) => ({ name, email, department, roll_number }));
  const rows = parse();
  const submit = async () => {
    setBusy(true); setError('');
    try { const r = await universitiesApi.addStudentsBulk(college.id, { students: rows }); setResult(r.data); onDone(); } catch (x) { setError(err(x, 'Could not create the accounts')); } finally { setBusy(false); }
  };
  const csv = () => {
    const body = ['e-mail,status,password', ...result.map((r) => `${r.email},${r.status}${r.reason ? ' (' + r.reason + ')' : ''},${r.password || ''}`)].join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([body], { type: 'text/csv' })); a.download = 'new-students.csv'; a.click();
  };
  return (
    <Modal title="Add many students" onClose={onClose} wide>
      {error && <Alert variant="error" className="mb-3">{error}</Alert>}
      {!result ? (
        <>
          <p className="mb-2 text-sm text-slate-600">One student per line: <code className="rounded bg-slate-100 px-1">name, e-mail, department, roll number</code></p>
          <textarea className={`${inputCls} h-44 font-mono text-xs`} value={text} onChange={(e) => setText(e.target.value)} placeholder={'Arjun Krishnan, arjun@example.com, CSE, 21CS001\nDivya Prakash, divya@example.com, IT, 21IT009'} />
          <div className="mt-3 flex items-center justify-between"><span className="text-xs text-slate-500">{rows.length} valid line{rows.length === 1 ? '' : 's'}</span>
            <div className="flex gap-2"><button type="button" className={btnGhost} onClick={onClose}>Cancel</button>
              <button type="button" className={btnPrimary} disabled={busy || !rows.length} onClick={submit}>{busy ? 'Creating…' : `Create ${rows.length} accounts`}</button></div></div>
        </>
      ) : (
        <>
          <p className="mb-2 text-sm text-slate-600">Passwords are shown only now. Download the list and hand them out securely.</p>
          <div className="max-h-64 overflow-y-auto rounded-2xl bg-[#F6F6FB] p-3 text-xs">
            {result.map((r) => <div key={r.email} className="flex justify-between gap-3 py-1"><span>{r.email}</span><span className="font-mono font-bold">{r.password || r.reason}</span></div>)}
          </div>
          <div className="mt-3 flex justify-end gap-2"><button type="button" className={btnGhost} onClick={csv}>Download CSV</button><button type="button" className={btnPrimary} onClick={onClose}>Done</button></div>
        </>
      )}
    </Modal>
  );
}

export default function CollegeStudents() {
  const [college, setCollege] = useState(null);
  const [students, setStudents] = useState(null);
  const [q, setQ] = useState('');
  const [mode, setMode] = useState(null); // 'one' | 'bulk'
  const [created, setCreated] = useState(null);
  const [error, setError] = useState('');
  const [none, setNone] = useState(false);
  const [expertise, setExpertise] = useState('');
  const [saved, setSaved] = useState(false);

  const load = useCallback((c) => universitiesApi.listStudents(c.id).then((r) => setStudents(r.data)).catch((e) => setError(err(e, 'Could not load students'))), []);
  useEffect(() => {
    universitiesApi.memberOf().then((r) => {
      const c = (r.data || []).find((x) => x.member_role === 'faculty_mentor' || x.member_role === 'admin');
      if (!c) { setNone(true); return; }
      setCollege(c); setExpertise((c.expertise || []).join(', ')); load(c);
    }).catch((e) => setError(err(e, 'Could not load your college')));
  }, [load]);

  const reset = async (s) => {
    if (!window.confirm(`Create a new one-time password for ${s.name}?`)) return;
    try { const r = await universitiesApi.resetStudentPassword(college.id, s.user_id); setCreated({ ...r.data, reset: true }); } catch (e) { setError(err(e, 'Could not reset')); }
  };
  const flip = async (s) => {
    try { await universitiesApi.switchStudent(college.id, s.user_id, s.active === false); load(college); } catch (e) { setError(err(e, 'Could not change')); }
  };

  if (none) return <Empty>Only faculty and college heads can add students.</Empty>;
  if (!college) return error ? <Alert variant="error">{error}</Alert> : <Skeleton className="h-96" />;
  const shown = (students || []).filter((s) => !q || `${s.name} ${s.email} ${s.roll_number} ${s.department}`.toLowerCase().includes(q.toLowerCase()));
  const depts = new Set((students || []).map((s) => s.department)).size;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><div className="text-lg font-extrabold">{college.name}</div><div className="text-xs text-slate-500">Students you added</div></div>
        <div className="flex gap-2">
          <button type="button" className={btnGhost} onClick={() => setMode('bulk')}><Upload size={13} className="mr-1.5 inline" /> Add many</button>
          <button type="button" className={btnPrimary} onClick={() => setMode('one')}><UserPlus size={14} className="mr-1.5 inline" /> Add student</button>
        </div>
      </div>
      {error && <Alert variant="error" dismissible onDismiss={() => setError('')}>{error}</Alert>}
      {!college.verified && <Alert variant="warning">Your college is waiting to be verified. You can add students once it is approved.</Alert>}
      <div className="grid gap-4 sm:grid-cols-2">
        <Kpi label="Students" value={students ? students.length : '…'} Icon={GraduationCap} tone="blue" />
        <Kpi label="Departments" value={students ? depts : '…'} Icon={GraduationCap} tone="violet" />
      </div>
      {college.member_role === 'faculty_mentor' && (
        <Panel title="My specialisations">
          <p className="mb-2 text-sm text-slate-500">Problems in these areas are matched to your college. Separate with commas, e.g. water treatment, solar power.</p>
          <div className="flex gap-2">
            <input className={inputCls} value={expertise} onChange={(e) => { setExpertise(e.target.value); setSaved(false); }} placeholder="Your areas of expertise" />
            <button type="button" className={btnPrimary} onClick={async () => {
              try { await universitiesApi.saveExpertise(college.id, expertise.split(',').map((x) => x.trim()).filter(Boolean)); setSaved(true); } catch (e) { setError(err(e, 'Could not save')); }
            }}>{saved ? 'Saved' : 'Save'}</button>
          </div>
        </Panel>
      )}
      <Panel title="Students" scroll="calc(100vh - 400px)">
        <input className={`${inputCls} mb-3 max-w-xs`} placeholder="Search name, roll number, department" value={q} onChange={(e) => setQ(e.target.value)} />
        {!students ? <Skeleton className="h-40" /> : shown.length === 0 ? <Empty>No students yet. Use “Add student” or “Add many”.</Empty> : (
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-white text-left text-xs text-slate-400"><tr><th className="py-2">Name</th><th>Roll no.</th><th>Department</th><th>E-mail</th><th /></tr></thead>
            <tbody>{shown.map((s) => <tr key={s.id} className="border-t border-slate-100"><td className="py-2.5 font-bold">{s.name}</td><td>{s.roll_number}</td><td><Pill>{s.department}</Pill></td><td className="text-xs">{s.email}{s.active === false && <Pill tone="rose" className="ml-2">Switched off</Pill>}</td>
              <td className="space-x-3 whitespace-nowrap text-right text-xs font-bold">
                <button type="button" className="text-[#3B6FD4] hover:underline" onClick={() => reset(s)}>Reset password</button>
                <button type="button" className="text-slate-500 hover:underline" onClick={() => flip(s)}>{s.active === false ? 'Switch on' : 'Switch off'}</button>
              </td></tr>)}</tbody>
          </table>
        )}
      </Panel>
      {mode === 'one' && <AddStudent college={college} onClose={() => setMode(null)} onDone={(r) => { setMode(null); setCreated(r); load(college); }} />}
      {mode === 'bulk' && <Bulk college={college} onClose={() => setMode(null)} onDone={() => load(college)} />}
      {created && <CredentialsDialog title={created.reset ? 'New one-time password' : 'Student account created'} onClose={() => setCreated(null)} rows={[{ label: 'E-mail', value: created.email }, { label: 'Password', value: created.password }]} />}
    </div>
  );
}
