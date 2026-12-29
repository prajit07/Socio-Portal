import { useCallback, useEffect, useState } from 'react';
import { GraduationCap, Mail, ShieldCheck, UserPlus, Users } from 'lucide-react';
import { Panel, Kpi, Pill, Empty, Skeleton, Modal, Field, inputCls, btnPrimary, btnGhost } from '../../components/gov/ui';
import { Alert } from '../../components/ui';
import { universitiesApi } from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import CredentialsDialog from './CredentialsDialog';
import CollegeProfile from './CollegeProfile';

const err = (e, d) => { const x = e?.response?.data?.detail; return typeof x === 'string' ? x : d; };

function AddFaculty({ college, domains, onClose, onDone }) {
  const [f, setF] = useState({ name: '', email: '', department: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError('');
    try { const r = await universitiesApi.addFaculty(college.id, f); onDone(r.data); } catch (x) { setError(err(x, 'Check the details and try again')); } finally { setBusy(false); }
  };
  return (
    <Modal title={`Add faculty · ${college.name}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3.5">
        {error && <Alert variant="error">{error}</Alert>}
        <Field label="Full name"><input required minLength={2} className={inputCls} value={f.name} onChange={set('name')} /></Field>
        <Field label="College e-mail" hint={`Must end with ${domains.map((d) => '@' + d).join(' or ')}. The faculty member confirms it with a code on first sign-in.`}>
          <input required type="email" className={inputCls} value={f.email} onChange={set('email')} />
        </Field>
        <Field label="Department"><input required className={inputCls} value={f.department} onChange={set('department')} placeholder="e.g. Computer Science" /></Field>
        <div className="flex justify-end gap-2 pt-1">
          <button type="button" className={btnGhost} onClick={onClose}>Cancel</button>
          <button type="submit" disabled={busy} className={btnPrimary}>{busy ? 'Creating…' : 'Create faculty account'}</button>
        </div>
      </form>
    </Modal>
  );
}

export default function CollegeFaculty() {
  const { user } = useAuth();
  const [college, setCollege] = useState(null);
  const [faculty, setFaculty] = useState(null);
  const [students, setStudents] = useState([]);
  const [tab, setTab] = useState('faculty');
  const [adding, setAdding] = useState(false);
  const [created, setCreated] = useState(null);
  const [q, setQ] = useState('');
  const [error, setError] = useState('');
  const [none, setNone] = useState(false);

  const load = useCallback(async (c) => {
    try {
      const [f, s] = await Promise.all([universitiesApi.listFaculty(c.id), universitiesApi.listStudents(c.id)]);
      setFaculty(f.data); setStudents(s.data);
    } catch (e) { setError(err(e, 'Could not load')); }
  }, []);

  useEffect(() => {
    universitiesApi.mine().then((r) => {
      const c = (r.data || [])[0];
      if (!c) { setNone(true); return; }
      setCollege(c); load(c);
    }).catch((e) => setError(err(e, 'Could not load your college')));
  }, [load]);

  if (none) return <Empty>Only a college head can manage faculty. Your account is not linked to a college.</Empty>;
  if (!college) return error ? <Alert variant="error">{error}</Alert> : <Skeleton className="h-96" />;

  const approved = college.verified;
  // Faculty must share the college's domain; for older colleges that is the head's own e-mail domain.
  const domains = college.domains?.length ? college.domains : [String(user?.email || '').split('@')[1]].filter(Boolean);
  const shown = (faculty || []).filter((f) => !q || `${f.name} ${f.email} ${f.department}`.toLowerCase().includes(q.toLowerCase()));
  const confirmed = (faculty || []).filter((f) => f.is_email_verified).length;

  const reset = async (f) => {
    if (!window.confirm(`Create a new one-time password for ${f.name}? The old one stops working.`)) return;
    try { const r = await universitiesApi.resetFacultyPassword(college.id, f.user_id); setCreated({ ...r.data, name: f.name, reset: true }); } catch (e) { setError(err(e, 'Could not reset')); }
  };
  const flip = async (f) => {
    try { await universitiesApi.switchFaculty(college.id, f.user_id, !f.active); load(college); } catch (e) { setError(err(e, 'Could not change')); }
  };
  const handOver = async (f) => {
    const others = (faculty || []).filter((x) => x.user_id !== f.user_id);
    const name = window.prompt(`Hand ${f.name}'s ${f.students} student(s) to which faculty member? Type the e-mail.\n${others.map((o) => o.email).join('\n')}`);
    const to = others.find((o) => o.email.toLowerCase() === (name || '').trim().toLowerCase());
    if (!name) return;
    if (!to) { setError('Type the e-mail of another faculty member of this college'); return; }
    try { await universitiesApi.transferStudents(college.id, f.user_id, to.user_id); load(college); } catch (e) { setError(err(e, 'Could not hand over')); }
  };
  const remove = async (f) => {
    if (!window.confirm(`Remove ${f.name}? They lose access straight away.`)) return;
    try { await universitiesApi.removeFaculty(college.id, f.user_id); load(college); } catch (e) { setError(err(e, 'Could not remove')); }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-lg font-extrabold">{college.name}</div>
          <div className="text-xs text-slate-500">{[college.district, college.state].filter(Boolean).join(', ')}</div>
        </div>
        <button type="button" className={btnPrimary} disabled={!approved} onClick={() => setAdding(true)}><UserPlus size={14} className="mr-1.5 inline" /> Add faculty</button>
      </div>

      {!approved && <Alert variant="warning">Your college is waiting to be verified by the platform reviewers. You can add faculty as soon as it is approved.</Alert>}
      {error && <Alert variant="error" dismissible onDismiss={() => setError('')}>{error}</Alert>}

      <div className="grid gap-4 sm:grid-cols-3">
        <Kpi label="Faculty" value={faculty ? faculty.length : '…'} Icon={Users} tone="violet" />
        <Kpi label="Mailbox confirmed" value={faculty ? `${confirmed}/${faculty.length}` : '…'} Icon={Mail} tone="green" />
        <Kpi label="Students" value={students.length} Icon={GraduationCap} tone="blue" />
      </div>

      <div className="flex gap-1 rounded-full bg-white p-1 shadow-sm w-fit">
        {[['faculty', 'Faculty'], ['students', 'All students'], ['profile', 'College profile']].map(([k, l]) => (
          <button key={k} type="button" onClick={() => setTab(k)} className={`rounded-full px-4 py-1.5 text-sm font-bold ${tab === k ? 'bg-[#1D2333] text-white' : 'text-slate-500'}`}>{l}</button>
        ))}
      </div>

      {tab === 'faculty' && (
        <Panel title="Faculty" scroll="calc(100vh - 420px)">
          <input className={`${inputCls} mb-3 max-w-xs`} placeholder="Search name, e-mail, department" value={q} onChange={(e) => setQ(e.target.value)} />
          {!faculty ? <Skeleton className="h-40" /> : shown.length === 0 ? <Empty>No faculty yet. Add the first one with “Add faculty”.</Empty> : (
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-white text-left text-xs text-slate-400"><tr><th className="py-2">Name</th><th>E-mail</th><th>Department</th><th>Students</th><th>Status</th><th /></tr></thead>
              <tbody>
                {shown.map((f) => (
                  <tr key={f.id} className="border-t border-slate-100">
                    <td className="py-2.5 font-bold">{f.name}</td><td className="text-xs">{f.email}</td><td>{f.department}</td><td>{f.students}</td>
                    <td>{!f.active ? <Pill tone="rose">Switched off</Pill> : f.is_email_verified ? <Pill tone="green"><ShieldCheck size={12} className="mr-1 inline" />Confirmed</Pill> : <Pill tone="orange">Waiting for first sign-in</Pill>}</td>
                    <td className="space-x-3 whitespace-nowrap text-right text-xs font-bold">
                      <button type="button" className="text-[#3B6FD4] hover:underline" onClick={() => reset(f)}>Reset password</button>
                      <button type="button" className="text-slate-500 hover:underline" onClick={() => flip(f)}>{f.active ? 'Switch off' : 'Switch on'}</button>
                      {f.students > 0 && <button type="button" className="text-slate-500 hover:underline" onClick={() => handOver(f)}>Hand over students</button>}
                      <button type="button" className="text-rose-500 hover:underline" onClick={() => remove(f)}>Remove</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Panel>
      )}

      {tab === 'students' && (
        <Panel title="All students of the college" scroll="calc(100vh - 420px)">
          {students.length === 0 ? <Empty>Students are added by your faculty.</Empty> : (
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-white text-left text-xs text-slate-400"><tr><th className="py-2">Name</th><th>Roll no.</th><th>Department</th><th>Added by</th></tr></thead>
              <tbody>
                {students.map((s) => (
                  <tr key={s.id} className="border-t border-slate-100"><td className="py-2.5 font-bold">{s.name}</td><td>{s.roll_number}</td><td>{s.department}</td>
                    <td className="text-xs text-slate-500">{(faculty || []).find((f) => f.user_id === s.added_by)?.name || '—'}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </Panel>
      )}

      {tab === 'profile' && <CollegeProfile college={college} />}

      {adding && <AddFaculty college={college} domains={domains} onClose={() => setAdding(false)} onDone={(r) => { setAdding(false); setCreated(r); load(college); }} />}
      {created && <CredentialsDialog title={created.reset ? 'New one-time password' : 'Faculty account created'} onClose={() => setCreated(null)}
        note={created.reset ? 'Share this securely. They must choose their own password when they sign in. It is shown only once.' : 'Share these details securely. On first sign-in, a code is sent to this college e-mail to confirm it, and they choose their own password. The password is shown only once.'}
        rows={[{ label: 'Name', value: created.name }, { label: 'E-mail', value: created.email }, { label: 'Password', value: created.password }]} />}
    </div>
  );
}
