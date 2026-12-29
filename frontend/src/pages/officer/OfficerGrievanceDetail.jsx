import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, MapPin, Clock, Tag, UserRound, HardHat } from 'lucide-react';
import GovShell from '../../components/gov/GovShell';
import PhotoPopup from '../../components/PhotoPopup';
import ForwardPanel from './ForwardPanel';
import { Panel, Empty, Skeleton, Pill, btnPrimary, btnGhost, inputCls } from '../../components/gov/ui';
import { Alert, Modal, TextArea } from '../../components/ui';
import { officerApi, fileUrl } from '../../api/client';
import { GrievanceStatus, PriorityTag, errorText, fmt } from './shared';

// Which buttons make sense for a status. The server still decides whether the officer may do it.
const ACTIONS = [
  { key: 'accept', label: 'Accept', perm: 'ACCEPT_COMPLAINT', when: ['ASSIGNED', 'REASSIGNED', 'ESCALATED'], style: 'bg-[#7DB4FF] text-[#1D2333]' },
  { key: 'status', label: 'Mark in progress', perm: 'UPDATE_COMPLAINT_STATUS', when: ['ACCEPTED'], style: 'bg-white text-[#1D2333] border border-slate-200', body: { status: 'IN_PROGRESS' } },
  { key: 'remarks', label: 'Add remark', perm: 'ADD_OFFICIAL_REMARK', when: ['ASSIGNED', 'ACCEPTED', 'IN_PROGRESS', 'REASSIGNED', 'ESCALATED', 'RESOLVED'], style: 'bg-white text-[#1D2333] border border-slate-200', needNote: true },
  { key: 'resolve', label: 'Resolve', perm: 'UPDATE_COMPLAINT_STATUS', when: ['ACCEPTED', 'IN_PROGRESS'], style: 'bg-emerald-500 text-white', needNote: true },
  { key: 'escalate', label: 'Escalate to parent office', perm: 'ESCALATE_COMPLAINT', when: ['ASSIGNED', 'ACCEPTED', 'IN_PROGRESS', 'REASSIGNED', 'ESCALATED'], style: 'bg-rose-500 text-white', optionalNote: true },
  { key: 'close', label: 'Close', perm: 'CLOSE_COMPLAINT', when: ['RESOLVED'], style: 'bg-[#1D2333] text-white', optionalNote: true },
];

function Fact({ Icon, label, children }) {
  return (
    <div className="flex items-start gap-3 rounded-2xl bg-[#F6F6FB] p-3.5">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white text-slate-500"><Icon size={16} /></span>
      <div className="min-w-0"><div className="text-[11px] font-semibold text-slate-400">{label}</div><div className="break-words text-sm font-bold">{children || '-'}</div></div>
    </div>
  );
}

export default function OfficerGrievanceDetail() {
  const { id } = useParams();
  const [g, setG] = useState(null);
  const [error, setError] = useState('');
  const [notFound, setNotFound] = useState(false);
  const [dialog, setDialog] = useState(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [tab, setTab] = useState('overview');
  const [staff, setStaff] = useState(null); // null = picker closed, else the options
  const [pick, setPick] = useState('');

  const load = useCallback(() => {
    officerApi.get(id)
      .then((r) => setG(r.data))
      .catch((e) => (e.response?.status === 404 ? setNotFound(true) : setError(errorText(e, 'Could not load complaint'))));
  }, [id]);
  // eslint-disable-next-line react/set-state-in-effect -- initial server data fetch
  useEffect(() => { load(); }, [load]);

  const run = async (a, text) => {
    setBusy(true);
    setError('');
    try {
      await officerApi.act(id, a.key, { ...(a.body || {}), note: text || undefined });
      setMessage(`${a.label}: done`);
      setDialog(null);
      setNote('');
      load();
    } catch (e) {
      setError(errorText(e, 'That action was not allowed'));
      setDialog(null);
    } finally {
      setBusy(false);
    }
  };
  const openStaff = async () => {
    try { const r = await officerApi.staffOptions(id); setStaff(r.data.items); setPick(r.data.current || ''); } catch (e) { setError(errorText(e, 'Could not load staff')); }
  };
  const saveStaff = async (employeeId) => {
    setBusy(true); setError('');
    try { await officerApi.assignStaff(id, { employee_id: employeeId || null }); setMessage(employeeId ? 'Staff member assigned' : 'Staff member taken off'); setStaff(null); load(); }
    catch (e) { setError(errorText(e, 'That was not allowed')); } finally { setBusy(false); }
  };
  const click = (a) => (a.needNote || a.optionalNote ? setDialog(a) : run(a, ''));
  const back = <Link to="/officer/grievances" className="flex items-center gap-1.5 rounded-full bg-white px-4 py-2 text-xs font-bold shadow-sm"><ArrowLeft size={14} /> Grievances</Link>;

  if (notFound) {
    return <GovShell title="Complaint not found" actions={back}><Alert variant="warning">This complaint does not exist, or it is outside your area.</Alert></GovShell>;
  }
  if (!g) return <GovShell title="Complaint" actions={back}>{error ? <Alert variant="error">{error}</Alert> : <Skeleton className="h-96" />}</GovShell>;

  const perms = new Set(g.permissions);
  const actions = ACTIONS.filter((a) => perms.has(a.perm) && a.when.includes(g.status));
  const tabs = [
    { key: 'overview', label: 'Overview' },
    { key: 'evidence', label: 'Evidence', count: g.evidence?.length ?? 0 },
    { key: 'history', label: 'History', count: g.history?.length || undefined },
    { key: 'routing', label: 'Routing' },
  ];

  return (
    <GovShell title={g.title} subtitle={`ID ${g.id} · ${g.office?.name} (${g.office?.level})`} tabs={tabs} tab={tab} onTab={setTab} actions={back}>
      {error && <Alert variant="error" dismissible onDismiss={() => setError('')} className="mb-4">{error}</Alert>}
      {message && <Alert variant="success" dismissible onDismiss={() => setMessage('')} className="mb-4">{message}</Alert>}
      {g.can_forward && <ForwardPanel id={g.id} reason={g.fallback_reason} />}
      {g.work_done_at && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <span>✅ <b>{g.assigned_staff?.name || 'Field staff'}</b> reported the work done on WhatsApp ({fmt(g.work_done_at)}). Check the photo, then resolve the complaint.</span>
          <button type="button" onClick={() => setTab('evidence')} className="rounded-full bg-emerald-600 px-3 py-1.5 text-xs font-extrabold text-white hover:bg-emerald-700">See the photo</button>
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-3">
        <div className="space-y-5 xl:col-span-2">
          {tab === 'overview' && (
            <Panel>
              <div className="mb-4 flex flex-wrap items-center gap-2"><GrievanceStatus status={g.status} /><PriorityTag priority={g.priority} />{g.also_reported > 0 && <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-extrabold text-amber-700">Also reported by {g.also_reported} other {g.also_reported === 1 ? 'citizen' : 'citizens'}</span>}{g.overdue && <span className="text-xs font-extrabold text-rose-500">OVERDUE</span>}</div>
              {g.description
                ? <p className="max-h-64 overflow-y-auto whitespace-pre-wrap text-sm leading-relaxed text-slate-700">{g.description}</p>
                : <p className="text-sm text-slate-500">You do not have permission to read the full details.</p>}
              <div className="mt-5 grid gap-3 sm:grid-cols-2">
                <Fact Icon={MapPin} label="Address">{g.address}</Fact>
                <Fact Icon={Tag} label="Category">{g.category}</Fact>
                <Fact Icon={Clock} label="Assigned">{fmt(g.assigned_at)}</Fact>
                <Fact Icon={Clock} label="Action deadline">{fmt(g.sla_due_at)}</Fact>
                {g.citizen && <Fact Icon={UserRound} label="Citizen">{g.citizen.name}</Fact>}
                <Fact Icon={HardHat} label="Staff sent">{g.assigned_staff ? `${g.assigned_staff.name} · ${g.assigned_staff.type}` : 'Nobody yet'}</Fact>
              </div>
            </Panel>
          )}

          {tab === 'evidence' && (
            <Panel title="Evidence" scroll="calc(100vh - 340px)">
              {g.evidence?.length ? (
                <ul className="space-y-2.5">
                  {g.evidence.map((e) => (
                    <li key={e.id} className="flex items-center justify-between gap-3 rounded-2xl bg-[#F6F6FB] px-4 py-3 text-sm">
                      <span className="flex items-center gap-3">
                        {e.type === 'image' && e.file_url && <PhotoPopup src={fileUrl(e.file_url)} alt="Evidence photo" />}
                        <span>
                          <b className="capitalize">{e.type}</b>
                          {e.from === 'staff' && <span className="ml-2 rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-bold text-emerald-700">After · field staff</span>}
                          {e.from === 'reporter' && <span className="ml-2 rounded-full bg-sky-100 px-2 py-0.5 text-[11px] font-bold text-sky-700">Before · reporter</span>}
                          {e.transcript ? ` — ${e.transcript}` : ''}
                          {e.removed && <span className="block text-xs text-slate-500">🗑️ Photo removed after the problem was resolved</span>}
                          {e.geo && (
                            <a className="block text-xs font-bold text-emerald-700 underline" target="_blank" rel="noreferrer"
                               href={`https://maps.google.com/?q=${e.geo.lat},${e.geo.lng}`}>
                              📍 Geo-verified{e.geo.distance_m != null ? ` · ${e.geo.distance_m} m from the complaint` : ''} ({e.geo.source === 'exif' ? 'GPS in photo' : 'current location'})
                            </a>
                          )}
                        </span>
                      </span>
                      {e.file_url && e.type !== 'image' && <a className="shrink-0 text-xs font-extrabold underline" href={fileUrl(e.file_url)} target="_blank" rel="noreferrer">Open</a>}
                    </li>
                  ))}
                </ul>
              ) : <Empty>{g.evidence ? 'No photos, audio or documents were attached yet.' : 'You do not have permission to see the evidence.'}</Empty>}
            </Panel>
          )}

          {tab === 'history' && (
            <Panel title="History" scroll="calc(100vh - 340px)">
              {g.history?.length ? (
                <ol className="relative space-y-5 border-l-2 border-slate-100 pl-6">
                  {g.history.map((h, i) => (
                    <li key={i} className="relative">
                      <span className="absolute -left-[31px] top-1 h-3 w-3 rounded-full border-2 border-white bg-[#1D2333]" />
                      <div className="text-sm font-extrabold capitalize">{h.event.replace('_', ' ')}{h.to_office && h.to_office !== h.from_office ? ` → ${h.to_office}` : ''}</div>
                      <div className="text-xs text-slate-400">{fmt(h.at)}</div>
                      {h.note && <div className="mt-1 rounded-xl bg-[#F6F6FB] px-3 py-2 text-sm text-slate-700">{h.note}</div>}
                    </li>
                  ))}
                </ol>
              ) : <Empty>You do not have permission to see the history.</Empty>}
            </Panel>
          )}

          {tab === 'routing' && (
            <Panel title="How it was routed">
              <div className="grid gap-3 sm:grid-cols-2">
                <Fact Icon={Tag} label="Method">{g.routing?.method}</Fact>
                <Fact Icon={Tag} label="Confidence">{Math.round((g.routing?.confidence || 0) * 100)}%</Fact>
                <Fact Icon={Tag} label="AI category">{g.ai?.category || g.category}</Fact>
                <Fact Icon={MapPin} label="Pin location">{g.routing?.evidence?.osm}</Fact>
              </div>
              {g.routing?.evidence?.matches?.length > 0 && (
                <div className="mt-5 max-h-64 overflow-y-auto">
                  <table className="w-full text-xs"><thead className="sticky top-0 bg-white text-left text-slate-400"><tr><th className="py-2">Place text</th><th>Matched office</th><th>Score</th></tr></thead>
                    <tbody>{g.routing.evidence.matches.map((m, i) => <tr key={i} className="border-t border-slate-100"><td className="py-2">{m.text}</td><td>{m.office} ({m.level})</td><td>{Math.round(m.score * 100)}%</td></tr>)}</tbody></table>
                </div>
              )}
            </Panel>
          )}
        </div>

        <div className="space-y-5">
          <Panel title="Actions">
            <div className="flex flex-col gap-2">
              {actions.map((a) => (
                <button key={a.key} disabled={busy} onClick={() => click(a)} className={`cursor-pointer rounded-2xl px-4 py-3 text-sm font-extrabold transition hover:opacity-90 disabled:opacity-50 ${a.style}`}>{a.label}</button>
              ))}
              {actions.length === 0 && <p className="text-sm text-slate-500">No actions are available to you on this complaint right now.</p>}
            </div>
          </Panel>
          {perms.has('UPDATE_COMPLAINT_STATUS') && !['RESOLVED', 'CLOSED'].includes(g.status) && !g.status.startsWith('PENDING') && (
            <Panel title="Field staff">
              {g.assigned_staff ? (
                <div className="rounded-2xl bg-[#F6F6FB] p-4">
                  <div className="text-sm font-extrabold">{g.assigned_staff.name}</div>
                  <div className="mt-1 flex items-center gap-2"><Pill tone="violet">{g.assigned_staff.type}</Pill>{g.assigned_staff.phone && <span className="text-xs text-slate-500">{g.assigned_staff.phone}</span>}</div>
                </div>
              ) : <p className="text-sm text-slate-500">Nobody has been sent yet.</p>}
              <div className="mt-3 flex flex-wrap gap-2">
                <button type="button" className={btnPrimary} onClick={openStaff} disabled={busy}>{g.assigned_staff ? 'Change staff' : 'Send staff'}</button>
                {g.assigned_staff && <button type="button" className={btnGhost} onClick={() => saveStaff(null)} disabled={busy}>Take off</button>}
              </div>
            </Panel>
          )}
          <Panel title="Timeline">
            <div className="space-y-2 text-sm">
              <div className="flex justify-between"><span className="text-slate-500">Assigned</span><b>{fmt(g.assigned_at)}</b></div>
              <div className="flex justify-between"><span className="text-slate-500">Deadline</span><b className={g.overdue ? 'text-rose-500' : ''}>{fmt(g.sla_due_at)}</b></div>
            </div>
          </Panel>
        </div>
      </div>

      <Modal open={staff !== null} onClose={() => setStaff(null)} title="Send field staff"
        footer={<>
          <button onClick={() => setStaff(null)} className="cursor-pointer rounded-full bg-slate-100 px-5 py-2 text-sm font-bold">Cancel</button>
          <button disabled={busy || !pick} onClick={() => saveStaff(pick)} className="cursor-pointer rounded-full bg-[#1D2333] px-5 py-2 text-sm font-bold text-white disabled:opacity-40">Send</button>
        </>}>
        {staff && staff.length === 0 && <p className="text-sm text-slate-500">No staff are registered for this office yet. The office adds them under Staff.</p>}
        <div className="max-h-72 space-y-2 overflow-y-auto">
          {(staff || []).map((e) => (
            <label key={e.id} className={`flex cursor-pointer items-center justify-between gap-3 rounded-2xl border px-4 py-3 text-sm ${pick === e.id ? 'border-[#1D2333] bg-[#F6F6FB]' : 'border-slate-200'}`}>
              <span className="flex items-center gap-3"><input type="radio" name="staff" checked={pick === e.id} onChange={() => setPick(e.id)} /><span><b>{e.name}</b><span className="block text-xs text-slate-500">{e.type}{e.office ? ` · ${e.office}` : ''}</span></span></span>
              <span className="text-xs text-slate-400">{e.open_complaints} open</span>
            </label>
          ))}
        </div>
      </Modal>

      <Modal open={!!dialog} onClose={() => setDialog(null)} title={dialog?.label}
        footer={<>
          <button onClick={() => setDialog(null)} className="cursor-pointer rounded-full bg-slate-100 px-5 py-2 text-sm font-bold">Cancel</button>
          <button disabled={busy || (dialog?.needNote && note.trim().length < 3)} onClick={() => run(dialog, note.trim())} className="cursor-pointer rounded-full bg-[#1D2333] px-5 py-2 text-sm font-bold text-white disabled:opacity-40">Confirm</button>
        </>}>
        <TextArea label={dialog?.needNote ? 'Note (required)' : 'Note (optional)'} value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
      </Modal>
    </GovShell>
  );
}
