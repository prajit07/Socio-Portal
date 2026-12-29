import { useEffect, useState } from 'react';
import { problemsApi } from '../api/client';
import { Alert, Button } from './ui';

/** After the office marks a complaint resolved, the person who reported it says whether it really is. */
export default function ResolvedFeedback({ problemId, onChanged }) {
  const [state, setState] = useState('none'); // none | ask | thanks | reopened
  useEffect(() => { problemsApi.feedbackState(problemId).then((r) => setState(r.data.can ? 'ask' : 'none')).catch(() => {}); }, [problemId]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const send = async (fixed) => {
    setBusy(true); setError('');
    try {
      await problemsApi.feedback(problemId, fixed);
      setState(fixed ? 'thanks' : 'reopened');
      if (!fixed) onChanged?.();
    } catch (e) {
      const d = e?.response?.data?.detail;
      setError(typeof d === 'string' ? d : 'Could not send your answer');
    } finally { setBusy(false); }
  };
  if (state === 'none') return null;
  if (state === 'thanks') return <Alert variant="success" className="mt-4">Thank you for confirming.</Alert>;
  if (state === 'reopened') return <Alert variant="warning" className="mt-4">We told the office it is not fixed and reopened it.</Alert>;
  return (
    <div className="mt-4 rounded-2xl border border-emerald-200 bg-emerald-50 p-4">
      <div className="text-sm font-bold text-emerald-900">The office says this is resolved. Is it really fixed?</div>
      {error && <Alert variant="error" className="mt-2">{error}</Alert>}
      <div className="mt-3 flex gap-2">
        <Button size="sm" disabled={busy} onClick={() => send(true)}>Yes, it is fixed</Button>
        <Button size="sm" variant="outline" disabled={busy} onClick={() => send(false)}>No, still a problem</Button>
      </div>
    </div>
  );
}
