import { useCallback, useEffect, useState } from 'react';
import { Panel, Empty, Skeleton, btnPrimary, btnGhost, Pill } from '../components/gov/ui';
import { Alert } from '../components/ui';
import { universitiesApi } from '../api/client';

const err = (e, d) => { const x = e?.response?.data?.detail; return typeof x === 'string' ? x : d; };

/** Colleges whose e-mail domain the registry could not confirm. A reviewer approves or declines each. */
export default function ReviewColleges() {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState('');
  const load = useCallback(() => universitiesApi.pendingReviews().then((r) => setRows(r.data)).catch((e) => setError(err(e, 'Could not load'))), []);
  useEffect(() => { load(); }, [load]);

  const decide = async (c, approve) => {
    const verb = approve ? `Approve ${c.name}? Faculty may then use @${c.domain}.` : `Decline ${c.name}? The head loses the claim.`;
    if (!window.confirm(verb)) return;
    try { await universitiesApi.review(c.id, { approve }); load(); } catch (e) { setError(err(e, 'Could not save')); }
  };

  return (
    <div className="space-y-4">
      {error && <Alert variant="error" dismissible onDismiss={() => setError('')}>{error}</Alert>}
      <Panel title="Colleges waiting for review">
        <p className="mb-3 text-sm text-slate-500">The head confirmed their mailbox, but the college is not in the registry with that domain. Check the website and the e-mail address match the college before approving.</p>
        {!rows ? <Skeleton className="h-32" /> : rows.length === 0 ? <Empty>Nothing waiting.</Empty> : (
          <div className="space-y-3">
            {rows.map((c) => (
              <div key={c.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-[#F6F6FB] p-4">
                <div className="min-w-0">
                  <div className="font-extrabold">{c.name}</div>
                  <div className="text-xs text-slate-500">{[c.district, c.state].filter(Boolean).join(', ')}{c.website && <> · <a className="text-[#3B6FD4] underline" href={c.website} target="_blank" rel="noreferrer">{c.website}</a></>}</div>
                  <div className="mt-1 text-xs">Head: <b>{c.head_name}</b> · {c.head_email} <Pill tone="orange">@{c.domain}</Pill></div>
                </div>
                <div className="flex gap-2"><button type="button" className={btnGhost} onClick={() => decide(c, false)}>Decline</button><button type="button" className={btnPrimary} onClick={() => decide(c, true)}>Approve</button></div>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}
