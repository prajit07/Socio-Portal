import { useState, useEffect, useMemo } from 'react';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, PieChart, Pie, Cell,
  LineChart, Line, AreaChart, Area, RadarChart, Radar, PolarGrid, PolarAngleAxis, PolarRadiusAxis,
} from 'recharts';
import { Layers, CheckCircle2, TrendingUp, Users, FileCheck2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import GovShell from '../components/gov/GovShell';
import { Panel, Kpi, BarRow, Empty, Skeleton, chartTip } from '../components/gov/ui';
import { CHART, INK, LIME } from '../components/gov/theme';
import { governmentApi } from '../api/client';
import { Alert } from '../components/ui';
import { asData } from '../lib/utils';

const PRIORITY_COLORS = { low: '#94A3B8', medium: '#F59E0B', high: '#F97316', critical: '#EF4444' };
const axis = { fontSize: 11, fill: '#8A94A6' };

export default function GovAnalytics() {
  const { t } = useTranslation();
  const [tab, setTab] = useState('trends');
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    governmentApi.analytics()
      .then((r) => setData(asData(r)))
      .catch((e) => setError(e.response?.data?.detail || t('Failed to load analytics.')));
  }, [t]);

  const k = data?.kpis || {};
  const statusData = useMemo(() => (data?.by_status || []).map((x) => ({ name: x.status.replace(/_/g, ' '), value: x.count })), [data]);
  const categoryData = useMemo(() => (data?.by_category || []).map((x) => ({ name: x.category, count: x.count })), [data]);
  const priorityData = useMemo(() => (data?.by_priority || []).map((x) => ({ name: x.priority, count: x.count, fill: PRIORITY_COLORS[x.priority] || '#CBD5E1' })), [data]);
  const districts = data?.by_district || [];
  const months = data?.monthly_trends || [];
  const catTrends = data?.category_trends || [];
  const stages = data?.collaboration_stages || [];
  const trendMonths = catTrends[0]?.data?.map((d) => d.month) || [];
  const merged = useMemo(() => trendMonths.map((month) => {
    const point = { month };
    catTrends.forEach((ct) => { point[ct.category] = ct.data.find((d) => d.month === month)?.count || 0; });
    return point;
  }), [catTrends, trendMonths]);

  const tabs = [
    { key: 'trends', label: t('Trends') },
    { key: 'geography', label: t('Geography'), count: districts.length || undefined },
    { key: 'categories', label: t('Categories') },
    { key: 'collab', label: t('Collaboration') },
  ];
  const maxDistrict = Math.max(1, ...districts.map((d) => d.count));

  return (
    <GovShell title={t('Analytics')} subtitle={t('Deep insights into societal innovation activity across all sectors.')} tabs={tabs} tab={tab} onTab={setTab}>
      {error && <Alert variant="danger" className="mb-5">{error}</Alert>}
      {!data && !error && <div className="grid gap-5 lg:grid-cols-3"><Skeleton className="h-24" /><Skeleton className="h-24" /><Skeleton className="h-24" /><Skeleton className="h-80 lg:col-span-3" /></div>}
      {data && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-5">
            <Kpi label={t('Total Problems')} value={k.total_problems || 0} Icon={Layers} tone="violet" />
            <Kpi label={t('Resolved')} value={k.resolved || 0} Icon={CheckCircle2} tone="green" />
            <Kpi label={t('Completion Rate')} value={`${k.completion_rate || 0}%`} Icon={TrendingUp} tone="yellow" />
            <Kpi label={t('Beneficiaries')} value={(k.total_beneficiaries || 0).toLocaleString()} Icon={Users} tone="orange" />
            <Kpi label={t('Impact Reports')} value={k.impact_reports || 0} Icon={FileCheck2} tone="blue" />
          </div>

          {tab === 'trends' && (
            <div className="grid gap-5 xl:grid-cols-3">
              <Panel title={t('Monthly Problem Submissions')} className="xl:col-span-2">
                {months.length ? (
                  <ResponsiveContainer width="100%" height={300}>
                    <AreaChart data={months}>
                      <defs><linearGradient id="gArea" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#6C5CE7" stopOpacity={0.3} /><stop offset="100%" stopColor="#6C5CE7" stopOpacity={0} /></linearGradient></defs>
                      <CartesianGrid vertical={false} stroke="#EEF0F6" />
                      <XAxis dataKey="month" axisLine={false} tickLine={false} tick={axis} />
                      <YAxis axisLine={false} tickLine={false} tick={axis} allowDecimals={false} width={30} />
                      <Tooltip contentStyle={chartTip} />
                      <Area type="monotone" dataKey="count" stroke="#6C5CE7" strokeWidth={3} fill="url(#gArea)" />
                    </AreaChart>
                  </ResponsiveContainer>
                ) : <Empty>{t('No monthly trend data.')}</Empty>}
              </Panel>
              <Panel title={t('Status Breakdown')}>
                {statusData.length ? (
                  <ResponsiveContainer width="100%" height={300}>
                    <PieChart>
                      <Pie data={statusData} cx="50%" cy="45%" innerRadius={55} outerRadius={90} paddingAngle={3} dataKey="value" stroke="none">
                        {statusData.map((_, i) => <Cell key={i} fill={CHART[i % CHART.length]} />)}
                      </Pie>
                      <Tooltip contentStyle={chartTip} />
                      <Legend iconType="circle" wrapperStyle={{ fontSize: 11 }} />
                    </PieChart>
                  </ResponsiveContainer>
                ) : <Empty>{t('No status data.')}</Empty>}
              </Panel>
              <Panel title={t('Priority Distribution')} className="xl:col-span-3">
                {priorityData.length ? (
                  <ResponsiveContainer width="100%" height={220}>
                    <BarChart data={priorityData} barSize={46}>
                      <CartesianGrid vertical={false} stroke="#EEF0F6" />
                      <XAxis dataKey="name" axisLine={false} tickLine={false} tick={axis} />
                      <YAxis axisLine={false} tickLine={false} tick={axis} allowDecimals={false} width={30} />
                      <Tooltip cursor={{ fill: '#F3F3F8' }} contentStyle={chartTip} />
                      <Bar dataKey="count" radius={[12, 12, 12, 12]}>{priorityData.map((e, i) => <Cell key={i} fill={e.fill} />)}</Bar>
                    </BarChart>
                  </ResponsiveContainer>
                ) : <Empty>{t('No priority data.')}</Empty>}
              </Panel>
            </div>
          )}

          {tab === 'geography' && (
            <div className="grid gap-5 xl:grid-cols-3">
              <Panel title={t('Problems by District')} className="xl:col-span-2" scroll="calc(100vh - 360px)">
                {districts.length ? (
                  <ResponsiveContainer width="100%" height={Math.max(300, districts.length * 34)}>
                    <BarChart data={districts} layout="vertical" margin={{ left: 10, right: 20 }} barSize={16}>
                      <CartesianGrid horizontal={false} stroke="#EEF0F6" />
                      <XAxis type="number" axisLine={false} tickLine={false} tick={axis} allowDecimals={false} />
                      <YAxis type="category" dataKey="district" axisLine={false} tickLine={false} tick={{ ...axis, fill: '#475569' }} width={130} />
                      <Tooltip cursor={{ fill: '#F3F3F8' }} contentStyle={chartTip} />
                      <Bar dataKey="count" fill={INK} radius={[0, 10, 10, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : <Empty>{t('No district data.')}</Empty>}
              </Panel>
              <Panel title={t('Ranking')} scroll="calc(100vh - 360px)">
                <div className="space-y-3">
                  {districts.map((d, i) => <BarRow key={d.district} label={d.district} value={d.count} max={maxDistrict} color={i === 0 ? LIME : CHART[i % CHART.length]} />)}
                  {districts.length === 0 && <Empty>{t('No district data.')}</Empty>}
                </div>
              </Panel>
            </div>
          )}

          {tab === 'categories' && (
            <div className="grid gap-5 xl:grid-cols-2">
              <Panel title={t('Problems by Category')}>
                {categoryData.length ? (
                  <ResponsiveContainer width="100%" height={360}>
                    <BarChart data={categoryData}>
                      <CartesianGrid vertical={false} stroke="#EEF0F6" />
                      <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ ...axis, fontSize: 10 }} angle={-30} textAnchor="end" height={80} interval={0} />
                      <YAxis axisLine={false} tickLine={false} tick={axis} allowDecimals={false} width={30} />
                      <Tooltip cursor={{ fill: '#F3F3F8' }} contentStyle={chartTip} />
                      <Bar dataKey="count" radius={[10, 10, 10, 10]}>{categoryData.map((_, i) => <Cell key={i} fill={CHART[i % CHART.length]} />)}</Bar>
                    </BarChart>
                  </ResponsiveContainer>
                ) : <Empty>{t('No category data.')}</Empty>}
              </Panel>
              <Panel title={t('Category Trends (6 months)')}>
                {catTrends.length ? (
                  <ResponsiveContainer width="100%" height={360}>
                    <LineChart data={merged}>
                      <CartesianGrid vertical={false} stroke="#EEF0F6" />
                      <XAxis dataKey="month" axisLine={false} tickLine={false} tick={axis} />
                      <YAxis axisLine={false} tickLine={false} tick={axis} allowDecimals={false} width={30} />
                      <Tooltip contentStyle={chartTip} />
                      <Legend iconType="circle" wrapperStyle={{ fontSize: 11 }} />
                      {catTrends.map((ct, i) => <Line key={ct.category} type="monotone" dataKey={ct.category} stroke={CHART[i % CHART.length]} strokeWidth={2.5} dot={{ r: 3 }} />)}
                    </LineChart>
                  </ResponsiveContainer>
                ) : <Empty>{t('No category trend data.')}</Empty>}
              </Panel>
            </div>
          )}

          {tab === 'collab' && (
            <div className="grid gap-5 xl:grid-cols-2">
              <Panel title={t('Collaboration Stages')}>
                {stages.length === 0 ? <Empty>{t('No active collaborations.')}</Empty> : stages.length < 3 ? (
                  <div className="space-y-3">
                    {stages.map((s) => (
                      <div key={s.stage} className="flex items-center justify-between rounded-2xl bg-[#F6F6FB] px-4 py-3">
                        <span className="text-sm font-bold capitalize">{s.stage.replace(/_/g, ' ')}</span><span className="font-extrabold">{s.count}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height={300}>
                    <RadarChart data={stages.map((s) => ({ stage: s.stage.replace(/_/g, ' '), count: s.count }))}>
                      <PolarGrid stroke="#E2E8F0" /><PolarAngleAxis dataKey="stage" tick={{ fontSize: 11 }} /><PolarRadiusAxis tick={{ fontSize: 10 }} />
                      <Radar dataKey="count" stroke="#6C5CE7" fill="#6C5CE7" fillOpacity={0.25} /><Tooltip contentStyle={chartTip} />
                    </RadarChart>
                  </ResponsiveContainer>
                )}
              </Panel>
              <Panel title={t('Completion Funnel')}>
                <div className="space-y-4">
                  {[
                    [t('Total Submitted'), k.total_problems, '#6C5CE7'], [t('Open / In Review'), k.open, '#F59E0B'],
                    [t('Proposals'), k.proposals, '#3B82F6'], [t('Active Collaborations'), k.active_collaborations, '#10B981'], [t('Resolved'), k.resolved, '#1D2333'],
                  ].map(([label, v, color]) => {
                    const pct = k.total_problems ? Math.round(((v || 0) / k.total_problems) * 100) : 0;
                    return (
                      <div key={label}>
                        <div className="mb-1.5 flex justify-between text-xs"><span className="font-bold">{label}</span><span className="font-semibold text-slate-500">{v || 0} ({pct}%)</span></div>
                        <div className="h-3 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full" style={{ width: `${pct}%`, backgroundColor: color }} /></div>
                      </div>
                    );
                  })}
                </div>
              </Panel>
            </div>
          )}
        </div>
      )}
    </GovShell>
  );
}
