import { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, CartesianGrid } from 'recharts';
import {
  Layers, AlertCircle, CheckCircle2, TrendingUp, Handshake, FileText, GraduationCap, Factory, RefreshCw, ArrowUpRight,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import GovShell from '../components/gov/GovShell';
import { Panel, Kpi, Pill, BarRow, Empty, Skeleton, chartTip } from '../components/gov/ui';
import { CHART, LIME, INK } from '../components/gov/theme';
import RouteReview from '../components/RouteReview';
import { useAuth } from '../context/AuthContext';
import { governmentApi } from '../api/client';
import { Alert } from '../components/ui';
import { asData } from '../lib/utils';

const STATUS_TONE = {
  open: 'orange', validated: 'green', in_review: 'blue', proposal_submitted: 'yellow', in_collaboration: 'green',
  prototype: 'blue', pilot: 'green', implementation: 'green', implemented: 'green', closed: 'violet', duplicate: 'rose', rejected: 'rose',
};
const FEATURE_TONES = ['bg-orange-100 text-orange-600', 'bg-yellow-100 text-yellow-700', 'bg-violet-100 text-violet-600'];

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
}

export default function GovernmentDashboard() {
  const { user } = useAuth();
  const { t } = useTranslation();
  const [tab, setTab] = useState('overview');
  const [data, setData] = useState(null);
  const [boards, setBoards] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      const [a, b] = await Promise.all([governmentApi.analytics(), governmentApi.leaderboards()]);
      setData(asData(a));
      setBoards(asData(b));
      setError('');
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to load analytics.'));
    } finally {
      setBusy(false);
    }
  }, [t]);
  // eslint-disable-next-line react/set-state-in-effect -- initial server data fetch
  useEffect(() => { load(); }, [load]);

  const k = data?.kpis || {};
  const cats = data?.by_category || [];
  const statuses = data?.by_status || [];
  const months = data?.monthly_trends || [];
  const universities = boards?.universities || [];
  const industries = boards?.industries || [];
  const maxCat = Math.max(1, ...cats.map((c) => c.count));
  const lastMonth = months.length - 1;

  const tabs = [
    { key: 'overview', label: t('Overview') },
    { key: 'partners', label: t('Partners'), count: universities.length + industries.length || undefined },
    { key: 'review', label: t('Route review') },
  ];

  return (
    <GovShell
      title={`${t(greeting())}, ${user?.name?.split(' ')[0] || t('Officer')} 👋`}
      subtitle={t('Real-time national, state, and district oversight of societal innovation.')}
      tabs={tabs} tab={tab} onTab={setTab}
      actions={
        <button onClick={load} disabled={busy} className="flex cursor-pointer items-center gap-2 rounded-full bg-white px-4 py-2 text-xs font-bold shadow-sm disabled:opacity-50">
          <RefreshCw size={14} className={busy ? 'animate-spin' : ''} /> {busy ? t('Refreshing...') : t('Refresh')}
        </button>
      }
    >
      {error && <Alert variant="danger" className="mb-5">{error}</Alert>}
      {!data && !error && (
        <div className="grid gap-5 lg:grid-cols-3"><Skeleton className="h-28" /><Skeleton className="h-28" /><Skeleton className="h-28" /><Skeleton className="h-72 lg:col-span-2" /><Skeleton className="h-72" /></div>
      )}

      {data && tab === 'overview' && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <Kpi label={t('Total Problems')} value={k.total_problems || 0} sub={t('All reported')} Icon={Layers} tone="violet" />
            <Kpi label={t('Open')} value={k.open || 0} sub={t('Active queue')} Icon={AlertCircle} tone="orange" />
            <Kpi label={t('Resolved')} value={k.resolved || 0} sub={t('Verified impact')} Icon={CheckCircle2} tone="green" />
            <Kpi label={t('Completion Rate')} value={`${k.completion_rate || 0}%`} sub={t('Resolution ratio')} Icon={TrendingUp} tone="yellow" />
          </div>

          <div className="grid gap-5 xl:grid-cols-3">
            <div className="space-y-5 xl:col-span-2">
              <div>
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-[15px] font-extrabold">{t('Top categories')}</h2>
                  <Link to="/gov/analytics" className="text-xs font-bold text-slate-500 hover:text-[#1D2333]">{t('View all')}</Link>
                </div>
                <div className="grid gap-4 sm:grid-cols-3">
                  {cats.slice(0, 3).map((c, i) => (
                    <div key={c.category} className="rounded-3xl bg-white p-5 shadow-[0_1px_3px_rgba(29,35,51,0.06)]">
                      <span className={`flex h-10 w-10 items-center justify-center rounded-2xl text-sm font-extrabold ${FEATURE_TONES[i]}`}>{i + 1}</span>
                      <div className="mt-3 truncate text-sm font-extrabold">{c.category}</div>
                      <div className="mt-2 flex justify-between text-xs text-slate-500">
                        <span>{t('Problems')}</span><span className="font-extrabold text-[#1D2333]">{c.count}</span>
                      </div>
                      <div className="flex justify-between text-xs text-slate-500">
                        <span>{t('Share')}</span>
                        <span className="font-extrabold text-[#1D2333]">{k.total_problems ? Math.round((c.count / k.total_problems) * 100) : 0}%</span>
                      </div>
                    </div>
                  ))}
                  {cats.length === 0 && <Panel className="sm:col-span-3"><Empty>{t('No category data available.')}</Empty></Panel>}
                </div>
              </div>

              <Panel title={t('Monthly submissions')} action={<Pill tone="green">{months.reduce((s, m) => s + m.count, 0)} {t('Total')}</Pill>}>
                {months.length === 0 ? <Empty>{t('No monthly trend data.')}</Empty> : (
                  <ResponsiveContainer width="100%" height={250}>
                    <BarChart data={months} barSize={26}>
                      <CartesianGrid vertical={false} stroke="#EEF0F6" />
                      <XAxis dataKey="month" axisLine={false} tickLine={false} tick={{ fontSize: 11, fill: '#8A94A6' }} />
                      <YAxis axisLine={false} tickLine={false} allowDecimals={false} tick={{ fontSize: 11, fill: '#8A94A6' }} width={30} />
                      <Tooltip cursor={{ fill: '#F3F3F8' }} contentStyle={chartTip} />
                      <Bar dataKey="count" radius={[10, 10, 10, 10]}>
                        {months.map((_, i) => <Cell key={i} fill={i === lastMonth ? LIME : INK} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </Panel>

              <Panel title={t('Collaboration & partners')}>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[
                    [t('Active Collaborations'), k.active_collaborations, Handshake, 'bg-emerald-100 text-emerald-600'],
                    [t('Proposals'), k.proposals, FileText, 'bg-orange-100 text-orange-600'],
                    [t('Universities'), k.universities, GraduationCap, 'bg-violet-100 text-violet-600'],
                    [t('Industries'), k.industries, Factory, 'bg-sky-100 text-sky-600'],
                  ].map(([label, v, Icon, tone]) => (
                    <div key={label} className="rounded-2xl bg-[#F6F6FB] p-4">
                      <span className={`flex h-9 w-9 items-center justify-center rounded-xl ${tone}`}><Icon size={17} /></span>
                      <div className="mt-3 text-xl font-extrabold">{v || 0}</div>
                      <div className="text-[11px] font-semibold text-slate-500">{label}</div>
                    </div>
                  ))}
                </div>
              </Panel>
            </div>

            <div className="space-y-5">
              <div className="rounded-3xl p-6 text-white" style={{ backgroundColor: INK }}>
                <div className="text-xs font-bold uppercase tracking-wide text-slate-400">{t('Impact snapshot')}</div>
                <div className="mt-2 text-3xl font-extrabold" style={{ color: LIME }}>{(k.total_beneficiaries || 0).toLocaleString()}</div>
                <div className="text-sm text-slate-300">{t('citizens benefited across')} {k.impact_reports || 0} {t('impact reports')}</div>
                <Link to="/gov/impact-reports" className="mt-5 inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-extrabold text-[#1D2333]" style={{ backgroundColor: LIME }}>
                  {t('Open impact reports')} <ArrowUpRight size={14} />
                </Link>
              </div>

              <Panel title={t('Status breakdown')} scroll={320}>
                <div className="space-y-3">
                  {statuses.map((s) => (
                    <div key={s.status} className="flex items-center justify-between gap-3">
                      <Pill tone={STATUS_TONE[s.status] || 'violet'}>{s.status.replace(/_/g, ' ')}</Pill>
                      <span className="text-sm font-extrabold">{s.count}</span>
                    </div>
                  ))}
                  {statuses.length === 0 && <Empty>{t('No status data available.')}</Empty>}
                </div>
              </Panel>

              <Panel title={t('Category share')} scroll={300}>
                <div className="space-y-3">
                  {cats.map((c, i) => <BarRow key={c.category} label={c.category} value={c.count} max={maxCat} color={CHART[i % CHART.length]} />)}
                </div>
              </Panel>
            </div>
          </div>
        </div>
      )}

      {data && tab === 'partners' && (
        <div className="grid gap-5 lg:grid-cols-2">
          <Panel title={t('Top Universities')} action={<Pill tone="violet">{universities.length} {t('Total')}</Pill>} scroll="calc(100vh - 280px)">
            <ul className="space-y-2.5">
              {universities.map((u, i) => (
                <li key={u.id} className="flex items-center justify-between gap-3 rounded-2xl bg-[#F6F6FB] px-4 py-3">
                  <span className="flex min-w-0 items-center gap-3">
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-violet-100 text-[11px] font-extrabold text-violet-600">{i + 1}</span>
                    <span className="truncate text-sm font-bold">{u.name}</span>
                  </span>
                  <span className="flex shrink-0 items-center gap-2 text-xs text-slate-500">
                    {t('{{count}} members', { count: u.member_count ?? 0 })}
                    {u.verified && <Pill tone="green">{t('verified')}</Pill>}
                  </span>
                </li>
              ))}
              {universities.length === 0 && <Empty>{t('No universities yet.')}</Empty>}
            </ul>
          </Panel>
          <Panel title={t('Top Industries')} action={<Pill tone="green">{industries.length} {t('Total')}</Pill>} scroll="calc(100vh - 280px)">
            <ul className="space-y-2.5">
              {industries.map((u, i) => (
                <li key={u.id} className="flex items-center justify-between gap-3 rounded-2xl bg-[#F6F6FB] px-4 py-3">
                  <span className="flex min-w-0 items-center gap-3">
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-[11px] font-extrabold text-emerald-600">{i + 1}</span>
                    <span className="truncate text-sm font-bold">{u.name}</span>
                  </span>
                  <span className="flex shrink-0 items-center gap-2 text-xs text-slate-500">
                    {t('{{count}} collabs', { count: u.collaboration_count ?? 0 })}
                    {u.type && <Pill tone="yellow">{u.type}</Pill>}
                  </span>
                </li>
              ))}
              {industries.length === 0 && <Empty>{t('No industries yet.')}</Empty>}
            </ul>
          </Panel>
        </div>
      )}

      {tab === 'review' && <RouteReview />}
    </GovShell>
  );
}
