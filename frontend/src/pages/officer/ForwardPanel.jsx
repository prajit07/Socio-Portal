import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Send } from 'lucide-react';
import { officerApi } from '../../api/client';
import { btnPrimary, inputCls } from '../../components/gov/ui';
import { errorText } from './shared';

const LEVEL = { village: 'Village panchayat', block: 'Block', town_panchayat: 'Town panchayat', corporation: 'Corporation', zone: 'Corporation zone' };

// A complaint no local office matched came to the district office: send it on to the right one.
export default function ForwardPanel({ id, reason }) {
  const navigate = useNavigate();
  const [options, setOptions] = useState(null);
  const [query, setQuery] = useState('');
  const [pick, setPick] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    officerApi.forwardOptions(id)
      .then((r) => setOptions(r.data.items))
      .catch((e) => { setOptions([]); setError(errorText(e, 'Could not load the offices')); });
  }, [id]);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (options || []).filter((o) => !q || o.name.toLowerCase().includes(q)).slice(0, 200);
  }, [options, query]);

  const send = async () => {
    setBusy(true);
    setError('');
    try {
      await officerApi.act(id, 'forward', { office_id: pick, note: note.trim() || undefined });
      navigate('/officer/grievances', { replace: true });
    } catch (e) {
      setError(errorText(e, 'Could not forward the complaint'));
      setBusy(false);
    }
  };

  return (
    <div className="mb-4 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
      <p className="font-bold">📮 No local office matched this complaint, so it came to your district office.</p>
      {reason && <p className="mt-1 text-xs text-amber-800">{reason}</p>}
      <p className="mt-2">Send it to the panchayat, town panchayat or corporation that should handle it:</p>
      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        <input className={inputCls} placeholder="Search an office (e.g. Villivakkam, Anna Nagar)" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search offices" />
        <select className={inputCls} value={pick} onChange={(e) => setPick(e.target.value)} aria-label="Office to forward to">
          <option value="">{options === null ? 'Loading…' : shown.length ? 'Choose an office' : 'No office found'}</option>
          {shown.map((o) => <option key={o.id} value={o.id}>{o.name} · {LEVEL[o.level] || o.level}</option>)}
        </select>
        <input className={`${inputCls} sm:col-span-2`} placeholder="Note for the office (optional)" maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} aria-label="Note" />
      </div>
      {error && <p className="mt-2 text-xs font-bold text-rose-600">{error}</p>}
      <button type="button" disabled={!pick || busy} onClick={send} className={`${btnPrimary} mt-3 inline-flex items-center gap-2 disabled:opacity-50`}>
        <Send className="h-4 w-4" /> {busy ? 'Forwarding…' : 'Forward'}
      </button>
    </div>
  );
}
