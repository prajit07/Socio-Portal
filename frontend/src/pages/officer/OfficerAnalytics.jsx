import { useEffect, useState } from 'react';
import { ClipboardList, AlertTriangle, CheckCircle2, Percent } from 'lucide-react';
import { ResponsiveContainer, AreaChart, Area, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts';
import GovShell from '../../components/gov/GovShell';
import { Panel, Kpi, BarRow, Empty, Skeleton, chartTip } from '../../components/gov/ui';
import { CHART, INK, LIME } from '../../components/gov/theme';
import { Alert } from '../../components/ui';
import { officerApi } from '../../api/client';
import { STATUS_LABEL, errorText } from './shared';

/** Counts and trends over everything the officer may analyse. No complaint text or citizen data is ever shown here. */
export default function OfficerAnalytics() {
  const [data, setData] = useState(null);
  const [me, setMe] = useState(null);
  const [tab, setTab] = useState('overview');
  const [error, setError] = useState('');

  useEffect(() => {
    Promise.all([officerApi.me(), officerApi.analytics()])
      .then(([m, a]) => { setMe(m.data); setData(a.data); })
      .catch((e) => setError(errorText(e, 'Could not load analytics')));
  }, []);

  const tabs = [
    { key: 'overview', label: 'Overview' },
    { key: 'districts', label: 'Districts' },
    { key: 'categories', label: 'Categories' },
  ];
  const maxD = Math.max(1, ...(data?.by_district || []).map((d) => d.total));
  const maxC = Math.max(1, ...Object.values(data?.by_category || {}));
  const finished = data ? (data.by_status.RESOLVED || 0) + (data.by_status.CLOSED || 0) : 0;

  return (
    <GovShell title="Analytics" subtitle={me && `${me.designation} · counts and trends only`} tabs={tabs} tab={tab} onTab={setTab}>
      {error && <Alert variant="error">{error}</Alert>}
      {!data && !error && <div className="grid gap-4 sm:grid-cols-4"><Skeleton className="h-24" /><Skeleton className="h-24" /><Skeleton className="h-24" /><Skeleton className="h-24" /></div>}
      {data && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <Kpi label="Complaints" value={data.total} Icon={ClipboardList} tone="violet" />
            <Kpi label="Resolved or closed" value={finished} Icon={CheckCircle2} tone="green" />
            <Kpi label="Overdue" value={data.overdue} Icon={AlertTriangle} tone="rose" />
            <Kpi label="Resolution rate" value={`${data.resolution_rate}%`} Icon={Percent} tone="orange" />
          </div>

          {tab === 'overview' && (
            <div className="grid gap-5 xl:grid-cols-3">
              <Panel title="Complaints per month" className="xl:col-span-2">
                {data.monthly.length === 0 ? <Empty>No complaints yet.</Empty> : (
                  <div className="h-72">
                    <ResponsiveContainer>
                      <AreaChart data={data.monthly}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                        <Tooltip contentStyle={chartTip} />
                        <Area type="monotone" dataKey="count" stroke={INK} fill={LIME} fillOpacity={0.6} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </Panel>
              <Panel title="By status" scroll={320}>
                <div className="space-y-3">
                  {Object.entries(data.by_status).map(([s, n], i) => (
                    <BarRow key={s} label={STATUS_LABEL[s] || s} value={n} max={data.total || 1} color={CHART[i % CHART.length]} />
                  ))}
                </div>
              </Panel>
            </div>
          )}

          {tab === 'districts' && (
            <Panel title="District by district" scroll="calc(100vh - 380px)">
              <div className="space-y-4">
                {data.by_district.map((d, i) => (
                  <div key={d.district}>
                    <BarRow label={d.district} value={d.total} max={maxD} color={CHART[i % CHART.length]} />
                    <div className="mt-1 text-xs text-slate-500">{d.resolved} resolved · {d.overdue} overdue</div>
                  </div>
                ))}
                {data.by_district.length === 0 && <Empty>No complaints yet.</Empty>}
              </div>
            </Panel>
          )}

          {tab === 'categories' && (
            <Panel title="By category" scroll="calc(100vh - 380px)">
              <div className="space-y-3">
                {Object.entries(data.by_category).sort((a, b) => b[1] - a[1]).map(([c, n], i) => (
                  <BarRow key={c} label={c} value={n} max={maxC} color={CHART[i % CHART.length]} />
                ))}
                {Object.keys(data.by_category).length === 0 && <Empty>No complaints yet.</Empty>}
              </div>
            </Panel>
          )}
        </div>
      )}
    </GovShell>
  );
}
