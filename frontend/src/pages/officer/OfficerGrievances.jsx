import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import GovShell from '../../components/gov/GovShell';
import { Panel, Empty, Skeleton } from '../../components/gov/ui';
import { Alert } from '../../components/ui';
import { officerApi } from '../../api/client';
import { GrievanceStatus, LIST_TABS, PriorityTag, errorText, fmt } from './shared';

const PAGE = 20;

export default function OfficerGrievances() {
  const [params, setParams] = useSearchParams();
  const exact = params.get('status') || ''; // deep link from the dashboard, e.g. ?status=IN_PROGRESS
  const [tab, setTab] = useState(exact ? 'exact' : 'all');
  const [overdue, setOverdue] = useState(false);
  const [page, setPage] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  const status = tab === 'exact' ? exact : LIST_TABS.find((t) => t.key === tab)?.status || '';

  useEffect(() => {
    let live = true;
    officerApi.list({ status: status || undefined, overdue: overdue || undefined, skip: page * PAGE, limit: PAGE })
      .then((r) => { if (live) { setData(r.data); setError(''); } })
      .catch((e) => live && setError(errorText(e, 'Could not load complaints')));
    return () => { live = false; };
  }, [status, overdue, page]);

  const pick = (key) => { setTab(key); setPage(0); setData(null); if (params.get('status')) setParams({}); };
  const pages = data ? Math.ceil(data.total / PAGE) : 0;
  const tabs = [...(exact ? [{ key: 'exact', label: exact.replace(/_/g, ' ').toLowerCase() }] : []), ...LIST_TABS.map((t) => ({ key: t.key, label: t.label }))];

  return (
    <GovShell
      title="Grievances" subtitle="Complaints assigned to your office and the offices below it."
      tabs={tabs} tab={tab} onTab={pick}
      actions={
        <label className="flex cursor-pointer items-center gap-2 rounded-full bg-white px-4 py-2 text-xs font-bold shadow-sm">
          <input type="checkbox" checked={overdue} onChange={(e) => { setOverdue(e.target.checked); setPage(0); setData(null); }} /> Overdue only
        </label>
      }
    >
      {error && <Alert variant="error">{error}</Alert>}
      {!data && !error && <Skeleton className="h-80" />}
      {data && (
        <Panel pad={false} title={`${data.total} complaint${data.total === 1 ? '' : 's'}`}>
          {data.items.length === 0 ? <Empty>No complaints match.</Empty> : (
            <div className="mt-3 max-h-[calc(100vh-330px)] overflow-auto px-2 pb-2">
              <table className="w-full min-w-[820px] text-sm">
                <thead className="sticky top-0 z-10 bg-white text-left text-[11px] uppercase tracking-wide text-slate-400">
                  <tr><th className="px-4 py-3">Complaint</th><th className="px-3">Office</th><th className="px-3">Priority</th><th className="px-3">Status</th><th className="px-3">Due</th></tr>
                </thead>
                <tbody>
                  {data.items.map((g) => (
                    <tr key={g.id} className="border-t border-slate-100 hover:bg-[#F6F6FB]">
                      <td className="max-w-md px-4 py-3">
                        <Link to={`/officer/grievances/${g.id}`} className="font-extrabold hover:underline">{g.title}</Link>
                        <div className="truncate text-xs text-slate-500">{g.address || g.id}</div>
                      </td>
                      <td className="whitespace-nowrap px-3">{g.office?.name || '-'}</td>
                      <td className="px-3"><PriorityTag priority={g.priority} /></td>
                      <td className="px-3">
                        <GrievanceStatus status={g.status} />
                        {g.work_done_at && <span className="ml-2 whitespace-nowrap rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-extrabold text-emerald-700">✅ Work done · check</span>}
                      </td>
                      <td className={`whitespace-nowrap px-3 text-xs ${g.overdue ? 'font-extrabold text-rose-500' : ''}`}>{fmt(g.sla_due_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {pages > 1 && (
            <div className="flex items-center justify-center gap-3 border-t border-slate-100 py-3">
              <button disabled={page === 0} onClick={() => setPage(page - 1)} className="cursor-pointer rounded-full bg-[#F3F3F8] px-4 py-1.5 text-xs font-bold disabled:opacity-40">Previous</button>
              <span className="text-xs font-semibold text-slate-500">Page {page + 1} of {pages}</span>
              <button disabled={page + 1 >= pages} onClick={() => setPage(page + 1)} className="cursor-pointer rounded-full bg-[#F3F3F8] px-4 py-1.5 text-xs font-bold disabled:opacity-40">Next</button>
            </div>
          )}
        </Panel>
      )}
    </GovShell>
  );
}
