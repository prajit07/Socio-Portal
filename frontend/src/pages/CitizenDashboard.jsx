import { useState, useEffect, useCallback, useMemo } from 'react';
import { Link } from 'react-router-dom';
import { Plus, Search, FileText, CheckCircle2, Clock, Percent, MapPin, ChevronRight } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../context/AuthContext';
import { problemsApi } from '../api/client';
import ProblemDeleteButton from '../components/ProblemDeleteButton';
import { StatusBadge, PriorityBadge, Alert, ListSkeleton } from '../components/ui';
import { Panel, Kpi, Tabs, Empty, BarRow } from '../components/gov/ui';
import { CHART, INK, LIME } from '../components/gov/theme';

// Where a problem is on its way, as a share of the whole journey.
const PROGRESS = { pending_validation: 10, open: 25, validated: 45, in_review: 55, proposal_submitted: 70, in_collaboration: 82, implemented: 100, closed: 100 };
const OPEN = ['pending_validation', 'open', 'validated', 'in_review'];
const MOVING = ['proposal_submitted', 'in_collaboration'];
const DONE = ['implemented', 'closed'];

const STEPS = [
  ['You report it', 'Describe the problem, add a photo and pin the place on the map.'],
  ['We check it', 'It is read, categorised and sent to the office that looks after that area.'],
  ['People work on it', 'The office, and teams of students and companies, plan a fix.'],
  ['It gets solved', 'You can see every step here until it is marked done.'],
];

function ProgressBar({ status }) {
  const pct = PROGRESS[status] ?? 20;
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100" aria-label={`${pct}% of the way`}>
      <div className="h-full rounded-full" style={{ width: `${pct}%`, backgroundColor: pct === 100 ? '#22C55E' : '#3B82F6' }} />
    </div>
  );
}

function ProblemCard({ p, userId, onDeleted }) {
  return (
    <div className="flex items-start gap-4 rounded-2xl bg-[#F6F6FB] p-4 transition hover:bg-[#EDEDF7]">
      <Link to={`/problems/${p.id}`} className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="truncate text-sm font-extrabold">{p.title}</span>
          <StatusBadge status={p.status} />
          {p.ai_priority && <PriorityBadge priority={p.ai_priority} />}
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-x-3 text-xs text-slate-500">
          {p.address && <span className="flex items-center gap-1"><MapPin size={12} />{p.address}</span>}
          <span>{new Date(p.created_at).toLocaleDateString()}</span>
        </div>
        <div className="mt-3"><ProgressBar status={p.status} /></div>
      </Link>
      <div className="flex shrink-0 items-center gap-1">
        <ProblemDeleteButton problemId={p.id} canDelete={userId === p.submitter_id} onDeleted={onDeleted} />
        <Link to={`/problems/${p.id}`} className="rounded-full p-1.5 text-slate-400 hover:bg-white" aria-label="Open"><ChevronRight size={18} /></Link>
      </div>
    </div>
  );
}

export default function CitizenDashboard() {
  const { user } = useAuth();
  const { t } = useTranslation();
  const [problems, setProblems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [tab, setTab] = useState('overview');
  const [filter, setFilter] = useState('all');
  const [query, setQuery] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await problemsApi.list({ limit: 50, mine_only: true });
      if (!Array.isArray(res.data)) throw new Error('unexpected answer');
      setProblems(res.data);
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to load your problems.'));
    } finally {
      setLoading(false);
    }
  }, [t]);
  useEffect(() => { load(); }, [load]);

  const stats = useMemo(() => {
    const total = problems.length;
    const count = (set) => problems.filter((p) => set.includes(p.status)).length;
    const done = count(DONE);
    return { total, open: count(OPEN), moving: count(MOVING), done, rate: total ? Math.round((done / total) * 100) : 0 };
  }, [problems]);

  const byCategory = useMemo(() => {
    const m = {};
    problems.forEach((p) => { const c = p.ai_category || 'Being checked'; m[c] = (m[c] || 0) + 1; });
    return Object.entries(m).sort((a, b) => b[1] - a[1]);
  }, [problems]);

  const shown = useMemo(() => problems.filter((p) => {
    if (filter === 'open' && !OPEN.includes(p.status)) return false;
    if (filter === 'moving' && !MOVING.includes(p.status)) return false;
    if (filter === 'done' && !DONE.includes(p.status)) return false;
    const q = query.trim().toLowerCase();
    return !q || [p.title, p.description, p.ai_category].some((x) => x?.toLowerCase().includes(q));
  }), [problems, filter, query]);

  const hour = new Date().getHours();
  const greeting = hour < 12 ? t('Good Morning') : hour < 17 ? t('Good Afternoon') : t('Good Evening');
  const first = (user?.name || '').split(' ')[0];
  const tabs = [
    { key: 'overview', label: t('Overview') },
    { key: 'problems', label: t('My problems'), count: stats.total || undefined },
    { key: 'guide', label: t('How it works') },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-3xl p-6 text-white" style={{ backgroundColor: INK }}>
        <div>
          <div className="text-sm text-slate-300">{greeting}, {first}</div>
          <h1 className="mt-1 text-2xl font-extrabold !text-white">{t("See your problems get solved")}</h1>
          <p className="mt-1 max-w-xl text-sm text-slate-300">{t('Report something that needs fixing in your area and follow it here, step by step.')}</p>
        </div>
        <Link to="/citizen/submit-problem" className="inline-flex items-center gap-2 rounded-full px-5 py-3 text-sm font-extrabold text-[#1D2333]" style={{ backgroundColor: LIME }}>
          <Plus size={16} /> {t('Report a problem')}
        </Link>
      </div>

      <Tabs tabs={tabs} tab={tab} onTab={setTab} />
      {error && <Alert variant="error">{error}</Alert>}
      {loading ? <ListSkeleton /> : (
        <>
          {tab === 'overview' && (
            <div className="space-y-5">
              <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
                <Kpi label={t('Reported')} value={stats.total} Icon={FileText} tone="violet" />
                <Kpi label={t('Waiting or checking')} value={stats.open} Icon={Clock} tone="orange" />
                <Kpi label={t('Being worked on')} value={stats.moving} Icon={Clock} tone="blue" />
                <Kpi label={t('Solved')} value={stats.done} sub={`${stats.rate}%`} Icon={CheckCircle2} tone="green" />
              </div>
              <div className="grid gap-5 xl:grid-cols-3">
                <Panel title={t('Latest reports')} className="xl:col-span-2" scroll={420}
                  action={<button type="button" className="cursor-pointer text-xs font-bold text-slate-500 hover:text-[#1D2333]" onClick={() => setTab('problems')}>{t('View all')}</button>}>
                  <div className="space-y-3">
                    {problems.slice(0, 6).map((p) => <ProblemCard key={p.id} p={p} userId={user?.id} onDeleted={load} />)}
                    {problems.length === 0 && <Empty>{t('You have not reported anything yet.')}</Empty>}
                  </div>
                </Panel>
                <Panel title={t('What you reported')} scroll={420}>
                  <div className="space-y-3">
                    {byCategory.map(([c, n], i) => <BarRow key={c} label={c} value={n} max={byCategory[0][1]} color={CHART[i % CHART.length]} />)}
                    {byCategory.length === 0 && <Empty>{t('Nothing to show yet.')}</Empty>}
                  </div>
                  <div className="mt-5 flex items-center gap-2 rounded-2xl bg-[#F6F6FB] p-3 text-xs text-slate-600"><Percent size={14} /> {t('{{n}}% of your reports are solved', { n: stats.rate })}</div>
                </Panel>
              </div>
            </div>
          )}

          {tab === 'problems' && (
            <Panel title={t('My problems')} pad={false}>
              <div className="flex flex-wrap items-center gap-3 px-6 pb-3 pt-4">
                <div className="relative">
                  <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                  <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t('Search your problems')}
                    className="w-64 rounded-full border border-slate-200 bg-[#F6F6FB] py-2 pl-9 pr-4 text-sm outline-none focus:border-[#7DB4FF]" />
                </div>
                <Tabs tabs={[{ key: 'all', label: t('All') }, { key: 'open', label: t('Waiting') }, { key: 'moving', label: t('In progress') }, { key: 'done', label: t('Solved') }]} tab={filter} onTab={setFilter} className="!shadow-none border border-slate-100" />
              </div>
              <div className="max-h-[calc(100vh-380px)] min-h-[200px] space-y-3 overflow-y-auto px-6 pb-5">
                {shown.map((p) => <ProblemCard key={p.id} p={p} userId={user?.id} onDeleted={load} />)}
                {shown.length === 0 && <Empty>{t('No problems match.')}</Empty>}
              </div>
            </Panel>
          )}

          {tab === 'guide' && (
            <Panel title={t('What happens after you report')}>
              <ol className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                {STEPS.map(([title, body], i) => (
                  <li key={title} className="rounded-2xl bg-[#F6F6FB] p-5">
                    <span className="flex h-8 w-8 items-center justify-center rounded-full text-sm font-extrabold text-[#1D2333]" style={{ backgroundColor: LIME }}>{i + 1}</span>
                    <div className="mt-3 text-sm font-extrabold">{t(title)}</div>
                    <p className="mt-1 text-xs leading-relaxed text-slate-500">{t(body)}</p>
                  </li>
                ))}
              </ol>
            </Panel>
          )}
        </>
      )}
    </div>
  );
}
