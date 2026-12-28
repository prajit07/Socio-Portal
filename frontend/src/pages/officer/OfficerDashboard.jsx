import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ClipboardList, Clock, CheckCircle2, AlertTriangle } from 'lucide-react';
import GovShell from '../../components/gov/GovShell';
import { Panel, Kpi, BarRow, Empty, Skeleton } from '../../components/gov/ui';
import { CHART, INK, LIME } from '../../components/gov/theme';
import { Alert } from '../../components/ui';
import { officerApi } from '../../api/client';
import { GrievanceRow, STATUS_LABEL, errorText } from './shared';

export default function OfficerDashboard() {
  const [me, setMe] = useState(null);
  const [stats, setStats] = useState(null);
  const [action, setAction] = useState([]);
  const [overdue, setOverdue] = useState([]);
  const [tab, setTab] = useState('overview');
  const [error, setError] = useState('');

  useEffect(() => {
    Promise.all([
      officerApi.me(), officerApi.dashboard(),
      officerApi.list({ status: 'ASSIGNED,REASSIGNED,ESCALATED', limit: 100 }),
      officerApi.list({ overdue: true, limit: 100 }),
    ])
      .then(([m, d, a, o]) => { setMe(m.data); setStats(d.data); setAction(a.data.items); setOverdue(o.data.items); })
      .catch((e) => setError(errorText(e, 'Could not load your office')));
  }, []);

  const by = stats?.by_status || {};
  const sum = (...k) => k.reduce((n, s) => n + (by[s] || 0), 0);
  const maxStatus = Math.max(1, ...Object.values(by));
  const maxPrio = Math.max(1, ...Object.values(stats?.by_priority || {}));

  const tabs = [
    { key: 'overview', label: 'Overview' },
    { key: 'action', label: 'Needs action', count: action.length || undefined },
    { key: 'overdue', label: 'Overdue', count: overdue.length || undefined },
  ];

  return (
    <GovShell
      title={me ? me.office?.name : 'My Office'}
      subtitle={me && `${me.designation || 'Officer'} · ${me.office?.level} office · you see this office and the offices under it`}
      tabs={tabs} tab={tab} onTab={setTab}
    >
      {error && <Alert variant="error">{error}</Alert>}
      {!stats && !error && <div className="grid gap-4 sm:grid-cols-4"><Skeleton className="h-24" /><Skeleton className="h-24" /><Skeleton className="h-24" /><Skeleton className="h-24" /></div>}
      {stats && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <Kpi label="All in my area" value={stats.total} Icon={ClipboardList} tone="violet" />
            <Kpi label="Waiting for action" value={sum('ASSIGNED', 'REASSIGNED', 'ESCALATED')} Icon={Clock} tone="orange" />
            <Kpi label="Overdue" value={stats.overdue} Icon={AlertTriangle} tone="rose" />
            <Kpi label="Resolved or closed" value={sum('RESOLVED', 'CLOSED')} Icon={CheckCircle2} tone="green" />
          </div>

          {tab === 'overview' && (
            <div className="grid gap-5 xl:grid-cols-3">
              <Panel title="Needs action" className="xl:col-span-2" scroll={420}
                action={<Link to="/officer/grievances" className="text-xs font-bold text-slate-500 hover:text-[#1D2333]">View all</Link>}>
                <div className="space-y-2.5">
                  {action.slice(0, 20).map((g) => <GrievanceRow key={g.id} g={g} Link={Link} />)}
                  {action.length === 0 && <Empty>Nothing is waiting for you. 🎉</Empty>}
                </div>
              </Panel>
              <div className="space-y-5">
                <div className="rounded-3xl p-6 text-white" style={{ backgroundColor: INK }}>
                  <div className="text-xs font-bold uppercase tracking-wide text-slate-400">Resolution rate</div>
                  <div className="mt-2 text-4xl font-extrabold" style={{ color: LIME }}>{stats.total ? Math.round((sum('RESOLVED', 'CLOSED') / stats.total) * 100) : 0}%</div>
                  <div className="text-sm text-slate-300">{sum('RESOLVED', 'CLOSED')} of {stats.total} complaints finished</div>
                </div>
                <Panel title="By status" scroll={240}>
                  <div className="space-y-3">
                    {Object.entries(by).map(([s, n], i) => (
                      <Link key={s} to={`/officer/grievances?status=${s}`} className="block"><BarRow label={STATUS_LABEL[s] || s} value={n} max={maxStatus} color={CHART[i % CHART.length]} /></Link>
                    ))}
                    {Object.keys(by).length === 0 && <Empty>Nothing yet.</Empty>}
                  </div>
                </Panel>
                <Panel title="By priority">
                  <div className="space-y-3">
                    {Object.entries(stats.by_priority).map(([p, n], i) => <BarRow key={p} label={p} value={n} max={maxPrio} color={CHART[(i + 4) % CHART.length]} />)}
                  </div>
                </Panel>
              </div>
            </div>
          )}

          {tab === 'action' && (
            <Panel title="Waiting for your action" scroll="calc(100vh - 380px)">
              <div className="space-y-2.5">{action.map((g) => <GrievanceRow key={g.id} g={g} Link={Link} />)}{action.length === 0 && <Empty>Nothing is waiting for you.</Empty>}</div>
            </Panel>
          )}
          {tab === 'overdue' && (
            <Panel title="Past their action deadline" scroll="calc(100vh - 380px)">
              <div className="space-y-2.5">{overdue.map((g) => <GrievanceRow key={g.id} g={g} Link={Link} />)}{overdue.length === 0 && <Empty>No complaint is overdue.</Empty>}</div>
            </Panel>
          )}
        </div>
      )}
    </GovShell>
  );
}
