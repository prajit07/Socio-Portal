import { useState, useEffect, useCallback, useMemo } from 'react';
import { Link } from 'react-router-dom';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ReferenceLine,
  Cell,
} from 'recharts';
import {
  Plus,
  SlidersHorizontal,
  Calendar,
  Download,
  Search,
  MapPin,
  Compass,
  MoreHorizontal,
  Sparkles,
  QrCode,
  FileText,
  CheckCircle2,
  Clock,
  AlertCircle,
  X,
} from 'lucide-react';
import Navbar from '../components/Navbar';
import { useAuth } from '../context/AuthContext';
import { problemsApi } from '../api/client';
import ProblemDeleteButton from '../components/ProblemDeleteButton';
import { Button, StatusBadge, PriorityBadge, Alert, ListSkeleton } from '../components/ui';
import { useTranslation } from 'react-i18next';

const MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

const STATUS_PROGRESS = {
  open: 25,
  validated: 45,
  in_review: 55,
  proposal_submitted: 70,
  in_collaboration: 82,
  implemented: 100,
  closed: 100,
};

function getGreeting(t) {
  const hour = new Date().getHours();
  if (hour < 12) return t('Good Morning');
  if (hour < 17) return t('Good Afternoon');
  return t('Good Evening');
}

function getInitials(name = '') {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return 'C';
  if (parts.length === 1) return parts[0][0].toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function buildMonthlySeries(problems) {
  const now = new Date();
  const buckets = [];
  for (let i = 5; i >= 0; i--) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    buckets.push({
      key: `${d.getFullYear()}-${d.getMonth()}`,
      month: MONTH_NAMES[d.getMonth()],
      pending: 0,
      resolved: 0,
      total: 0,
    });
  }
  const map = new Map(buckets.map((b) => [b.key, b]));
  problems.forEach((p) => {
    const d = new Date(p.created_at);
    const key = `${d.getFullYear()}-${d.getMonth()}`;
    const bucket = map.get(key);
    if (!bucket) return;
    bucket.total += 1;
    if (['implemented', 'closed'].includes(p.status)) {
      bucket.resolved += 1;
    } else {
      bucket.pending += 1;
    }
  });
  return buckets;
}

function CustomBarTooltip({ active, payload, label }) {
  if (!active || !payload || !payload.length) return null;
  const item = payload[0]?.payload;
  return (
    <div className="rounded-xl bg-[#1E293B] px-3.5 py-2.5 text-xs text-white shadow-lg">
      <div className="font-semibold mb-1">{label}</div>
      <div className="flex items-center gap-2 text-slate-200">
        <span className="h-2 w-2 rounded-full bg-[#3B82F6]" />
        <span>Resolved: {item?.resolved ?? 0}</span>
      </div>
      <div className="flex items-center gap-2 text-slate-300 mt-0.5">
        <span className="h-2 w-2 rounded-full bg-slate-400" />
        <span>In Progress: {item?.pending ?? 0}</span>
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
  const [statusFilter, setStatusFilter] = useState('all'); // all | open | review | resolved
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [timeframe, setTimeframe] = useState('6m'); // 6m | all
  const [infoSlide, setInfoSlide] = useState(0);

  const infoSlides = useMemo(
    () => [
      {
        badge: t("Today's info"),
        title: t('Civic Impact Update'),
        body: t('Track every reported issue from AI triage to verified community resolution in real time.'),
      },
      {
        badge: t('Pro Tip'),
        title: t('Faster Validation'),
        body: t('Include clear photos and an accurate map pin so local teams can review your report faster.'),
      },
      {
        badge: t('Community'),
        title: t('Collaborative Solutions'),
        body: t('Universities, researchers, and civic bodies team up to build solutions for validated issues.'),
      },
    ],
    [t]
  );

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await problemsApi.list({ limit: 50, mine_only: true });
      setProblems(res.data);
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to load your problems.'));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const stats = useMemo(() => {
    const total = problems.length;
    const open = problems.filter((p) => ['open', 'validated', 'in_review'].includes(p.status)).length;
    const review = problems.filter((p) => ['proposal_submitted', 'in_collaboration'].includes(p.status)).length;
    const resolved = problems.filter((p) => ['implemented', 'closed'].includes(p.status)).length;
    const resolutionRate = total > 0 ? Math.round((resolved / total) * 100) : 0;
    return { total, open, review, resolved, resolutionRate };
  }, [problems]);

  const monthlySeries = useMemo(() => buildMonthlySeries(problems), [problems]);

  const filteredProblems = useMemo(() => {
    return problems.filter((p) => {
      if (statusFilter === 'open' && !['open', 'validated', 'in_review'].includes(p.status)) return false;
      if (statusFilter === 'review' && !['proposal_submitted', 'in_collaboration'].includes(p.status)) return false;
      if (statusFilter === 'resolved' && !['implemented', 'closed'].includes(p.status)) return false;
      if (timeframe === '6m') {
        const sixMonthsAgo = new Date();
        sixMonthsAgo.setMonth(sixMonthsAgo.getMonth() - 6);
        if (new Date(p.created_at) < sixMonthsAgo) return false;
      }
      if (searchQuery.trim()) {
        const q = searchQuery.trim().toLowerCase();
        const hit =
          p.title?.toLowerCase().includes(q) ||
          p.description?.toLowerCase().includes(q) ||
          p.ai_category?.toLowerCase().includes(q);
        if (!hit) return false;
      }
      return true;
    });
  }, [problems, statusFilter, timeframe, searchQuery]);

  const handleDownloadCsv = () => {
    const headers = ['ID', 'Title', 'Status', 'Priority', 'Category', 'Created At'];
    const rows = filteredProblems.map((p) => [
      p.id,
      `"${(p.title || '').replace(/"/g, '""')}"`,
      p.status,
      p.ai_priority || '',
      p.ai_category || '',
      p.created_at,
    ]);
    const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'my-civic-reports.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const cycleFilter = () => {
    const order = ['all', 'open', 'review', 'resolved'];
    const next = order[(order.indexOf(statusFilter) + 1) % order.length];
    setStatusFilter(next);
  };

  const firstName = user?.name?.split(' ')[0] || t('Citizen');
  const activeSlide = infoSlides[infoSlide];
  const recentProgressItems = problems.slice(0, 2);
  const recentFeedItems = problems.slice(0, 3);
  const maxMonthlyVal = Math.max(1, ...monthlySeries.map((m) => m.total));

  return (
    <div className="min-h-screen bg-[#F5F7FB]">
      <Navbar />

      <main className="mx-auto max-w-[1320px] px-4 sm:px-6 lg:px-8 py-7">
        {/* Top Greeting + Primary CTA */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-5">
          <h1 className="text-2xl sm:text-[28px] font-bold tracking-tight text-[#2B62F6]">
            {getGreeting(t)},{' '}
            <span className="font-medium text-[#608AF9]">{firstName}!</span>
          </h1>
          <Link to="/citizen/submit-problem">
            <button
              type="button"
              className="inline-flex items-center gap-2 rounded-full bg-[#2B62F6] hover:bg-[#1E50D8] text-white text-sm font-semibold px-5 py-2.5 shadow-sm transition-colors cursor-pointer"
            >
              <Plus className="h-4 w-4" />
              {t('Report Problem')}
            </button>
          </Link>
        </div>

        {/* Sub-toolbar Pills */}
        <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={cycleFilter}
              className="inline-flex items-center gap-2 rounded-full bg-white border border-slate-200/80 px-4 py-2 text-xs font-semibold text-slate-700 hover:border-slate-300 shadow-[0_1px_2px_rgba(15,23,42,0.03)] transition-colors cursor-pointer"
            >
              <SlidersHorizontal className="h-3.5 w-3.5 text-slate-500" />
              <span>
                {t('Filter')}:{' '}
                <span className="text-[#2B62F6] capitalize">
                  {statusFilter === 'all' ? t('All') : statusFilter === 'review' ? t('In Progress') : t(statusFilter)}
                </span>
              </span>
            </button>

            <button
              type="button"
              onClick={() => setTimeframe((prev) => (prev === '6m' ? 'all' : '6m'))}
              className="inline-flex items-center gap-2 rounded-full bg-white border border-slate-200/80 px-4 py-2 text-xs font-semibold text-slate-700 hover:border-slate-300 shadow-[0_1px_2px_rgba(15,23,42,0.03)] transition-colors cursor-pointer"
            >
              <Calendar className="h-3.5 w-3.5 text-slate-500" />
              <span>{timeframe === '6m' ? t('Monthly (6M)') : t('All Time')}</span>
            </button>

            <button
              type="button"
              onClick={handleDownloadCsv}
              className="inline-flex items-center gap-2 rounded-full bg-white border border-slate-200/80 px-4 py-2 text-xs font-semibold text-slate-700 hover:border-slate-300 shadow-[0_1px_2px_rgba(15,23,42,0.03)] transition-colors cursor-pointer"
            >
              <Download className="h-3.5 w-3.5 text-slate-500" />
              <span>{t('Download Data')}</span>
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {searchOpen ? (
              <div className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#2B62F6]/40 px-3 py-1.5 shadow-sm">
                <Search className="h-3.5 w-3.5 text-[#2B62F6]" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder={t('Search reports...')}
                  className="w-36 sm:w-44 text-xs text-slate-700 placeholder-slate-400 focus:outline-none bg-transparent"
                  autoFocus
                />
                <button
                  type="button"
                  onClick={() => {
                    setSearchQuery('');
                    setSearchOpen(false);
                  }}
                  className="text-slate-400 hover:text-slate-600 cursor-pointer"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setSearchOpen(true)}
                aria-label={t('Search')}
                className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-white border border-slate-200/80 text-slate-600 hover:border-slate-300 shadow-[0_1px_2px_rgba(15,23,42,0.03)] transition-colors cursor-pointer"
              >
                <Search className="h-4 w-4" />
              </button>
            )}

            <Link
              to="/problems/map"
              className="inline-flex items-center gap-2 rounded-full bg-white border border-slate-200/80 px-4 py-2 text-xs font-semibold text-slate-700 hover:border-slate-300 shadow-[0_1px_2px_rgba(15,23,42,0.03)] transition-colors"
            >
              <MapPin className="h-3.5 w-3.5 text-slate-500" />
              <span>{t('Problem Map')}</span>
            </Link>

            <Link
              to="/problems"
              className="inline-flex items-center gap-2 rounded-full bg-white border border-slate-200/80 px-4 py-2 text-xs font-semibold text-slate-700 hover:border-slate-300 shadow-[0_1px_2px_rgba(15,23,42,0.03)] transition-colors"
            >
              <Compass className="h-3.5 w-3.5 text-slate-500" />
              <span>{t('Explore All')}</span>
            </Link>
          </div>
        </div>

        {error && <Alert variant="danger" className="mb-6">{error}</Alert>}

        {/* Top 4-Card Bento Row */}
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-5 mb-5">
          {/* Card 1: Pending vs Resolved Trend */}
          <div className="rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)] flex flex-col justify-between">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-[15px] font-bold text-slate-800">{t('Reports Pending')}</h2>
              <a
                href="#my-problems-list"
                className="rounded-full border border-slate-200 px-3 py-1 text-[11px] font-semibold text-slate-600 hover:bg-slate-50 transition-colors"
              >
                {t('Report')}
              </a>
            </div>
            <div className="flex items-center gap-2 mb-2 text-[11px] font-semibold">
              <span className="rounded-full bg-[#1E293B] text-white px-2.5 py-0.5">
                {stats.open + stats.review} {t('Open')}
              </span>
              <span className="rounded-full bg-blue-50 text-[#2B62F6] px-2.5 py-0.5">
                {stats.resolved} {t('Resolved')}
              </span>
            </div>
            <div className="h-32 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={monthlySeries} margin={{ top: 6, right: 6, left: -26, bottom: 0 }}>
                  <defs>
                    <linearGradient id="pendingGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#2B62F6" stopOpacity={0.18} />
                      <stop offset="100%" stopColor="#2B62F6" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#94A3B8' }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#94A3B8' }} axisLine={false} tickLine={false} />
                  <Tooltip content={<CustomBarTooltip />} />
                  <Area
                    type="monotone"
                    dataKey="pending"
                    stroke="#2B62F6"
                    strokeWidth={2}
                    fill="url(#pendingGrad)"
                  />
                  <Area
                    type="monotone"
                    dataKey="resolved"
                    stroke="#CBD5E1"
                    strokeWidth={2}
                    fill="none"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Card 2: Vibrant Blue Highlight Card */}
          <div className="rounded-3xl bg-gradient-to-br from-[#2B62F6] via-[#346BF7] to-[#4E83FA] p-5 text-white shadow-[0_10px_25px_rgba(43,98,246,0.22)] flex flex-col justify-between">
            <div className="flex items-center justify-between">
              <div className="h-9 w-9 rounded-full bg-white/20 backdrop-blur-sm flex items-center justify-center">
                <Sparkles className="h-4 w-4 text-white" />
              </div>
              <span className="rounded-full bg-white text-[#2B62F6] px-3 py-1 text-[11px] font-bold">
                {activeSlide.badge}
              </span>
            </div>

            <div className="my-4">
              <h2 className="text-lg font-bold leading-snug">{activeSlide.title}</h2>
              <p className="mt-1.5 text-xs leading-relaxed text-blue-100">
                {activeSlide.body}
              </p>
            </div>

            <div className="flex items-center gap-1.5">
              {infoSlides.map((_, idx) => (
                <button
                  key={idx}
                  type="button"
                  aria-label={`Slide ${idx + 1}`}
                  onClick={() => setInfoSlide(idx)}
                  className={`h-1.5 rounded-full transition-all cursor-pointer ${
                    idx === infoSlide ? 'w-10 bg-white' : 'w-6 bg-white/35 hover:bg-white/60'
                  }`}
                />
              ))}
            </div>
          </div>

          {/* Card 3: Resolution Trend Chart */}
          <div className="rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)] flex flex-col justify-between">
            <div className="flex items-center justify-between">
              <h2 className="text-[15px] font-bold text-slate-800">{t('Resolution Rate')}</h2>
              <Link
                to="/problems"
                className="h-7 w-7 rounded-full border border-slate-200 flex items-center justify-center text-slate-400 hover:text-slate-600"
              >
                <MoreHorizontal className="h-4 w-4" />
              </Link>
            </div>

            <div className="flex items-baseline gap-2.5 mt-2">
              <span className="text-3xl font-extrabold text-slate-900">{stats.resolutionRate}%</span>
              <span className="rounded-full bg-blue-50 text-[#2B62F6] px-2.5 py-0.5 text-[11px] font-semibold">
                +{stats.resolved} {t('resolved')}
              </span>
            </div>

            <div className="h-24 w-full mt-2">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={monthlySeries} margin={{ top: 4, right: 4, left: 4, bottom: 0 }}>
                  <defs>
                    <linearGradient id="trendGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#2B62F6" stopOpacity={0.22} />
                      <stop offset="100%" stopColor="#2B62F6" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#94A3B8' }} axisLine={false} tickLine={false} />
                  <Area
                    type="stepAfter"
                    dataKey="total"
                    stroke="#2B62F6"
                    strokeWidth={2}
                    fill="url(#trendGrad)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Card 4: Submission Progress */}
          <div className="rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)] flex flex-col justify-between">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-[15px] font-bold text-slate-800">{t('Report Progress')}</h2>
              <a
                href="#my-problems-list"
                className="h-7 w-7 rounded-full border border-slate-200 flex items-center justify-center text-slate-400 hover:text-slate-600"
              >
                <MoreHorizontal className="h-4 w-4" />
              </a>
            </div>

            {recentProgressItems.length === 0 ? (
              <div className="flex-1 flex flex-col items-center justify-center text-center py-4">
                <p className="text-xs text-slate-400">{t('No active reports yet.')}</p>
                <Link to="/citizen/submit-problem" className="mt-2 text-xs font-semibold text-[#2B62F6] hover:underline">
                  {t('Submit your first issue')}
                </Link>
              </div>
            ) : (
              <div className="space-y-4">
                {recentProgressItems.map((p) => {
                  const pct = STATUS_PROGRESS[p.status] ?? 25;
                  return (
                    <Link key={p.id} to={`/problems/${p.id}`} className="flex items-center gap-3 group">
                      <div className="h-10 w-10 shrink-0 rounded-full border border-slate-200 bg-slate-50 flex items-center justify-center text-[#2B62F6]">
                        <Calendar className="h-4 w-4" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-xs font-semibold text-slate-800 truncate group-hover:text-[#2B62F6]">
                            {new Date(p.created_at).toLocaleDateString(undefined, {
                              day: 'numeric',
                              month: 'short',
                              year: 'numeric',
                            })}
                          </p>
                          <span className="text-[11px] font-semibold text-slate-400">{pct}%</span>
                        </div>
                        <p className="text-[11px] text-slate-500 truncate mb-1.5">{p.title}</p>
                        <div className="h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
                          <div
                            className="h-full rounded-full bg-[#2B62F6] transition-all"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    </Link>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Bottom 12-Column Asymmetrical Bento Row */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 mb-8">
          {/* Left: Citizen Information */}
          <div className="lg:col-span-3 rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)] flex flex-col justify-between">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-[15px] font-bold text-slate-800">{t('Citizen Information')}</h2>
              <Link
                to="/profile"
                className="rounded-full border border-slate-200 px-3 py-1 text-[11px] font-semibold text-slate-600 hover:bg-slate-50 transition-colors"
              >
                {t('See Details')}
              </Link>
            </div>

            <div className="flex items-center justify-between gap-3 pb-4 border-b border-slate-100">
              <div className="flex items-center gap-3 min-w-0">
                <div className="h-11 w-11 shrink-0 rounded-full bg-blue-50 text-[#2B62F6] font-bold text-sm flex items-center justify-center border border-blue-100">
                  {getInitials(user?.name)}
                </div>
                <div className="min-w-0">
                  <p className="text-sm font-bold text-slate-900 truncate">{user?.name || t('Citizen User')}</p>
                  <p className="text-xs text-slate-400 capitalize">{user?.role || 'citizen'}</p>
                </div>
              </div>
              <div className="h-10 w-10 shrink-0 rounded-xl bg-slate-50 border border-slate-100 flex items-center justify-center text-slate-600">
                <QrCode className="h-5 w-5" />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4 pt-4">
              <div>
                <p className="text-[11px] text-slate-400">{t('Total Reported')}</p>
                <p className="text-sm font-bold text-slate-800 mt-0.5">{stats.total} {t('Issues')}</p>
              </div>
              <div>
                <p className="text-[11px] text-slate-400">{t('Active / Open')}</p>
                <p className="text-sm font-bold text-slate-800 mt-0.5">{stats.open} {t('Pending')}</p>
              </div>
              <div>
                <p className="text-[11px] text-slate-400">{t('In Collaboration')}</p>
                <p className="text-sm font-bold text-slate-800 mt-0.5">{stats.review} {t('Active')}</p>
              </div>
              <div>
                <p className="text-[11px] text-slate-400">{t('Account Email')}</p>
                <p className="text-xs font-semibold text-slate-700 mt-0.5 truncate">{user?.email || '—'}</p>
              </div>
            </div>
          </div>

          {/* Center: Monthly Problem Activity Bar Chart */}
          <div className="lg:col-span-6 rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)] flex flex-col justify-between">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <h2 className="text-[15px] font-bold text-slate-800">{t('Civic Report Activity')}</h2>
              <div className="flex items-center gap-4">
                <div className="flex items-center gap-3 text-xs text-slate-500">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-slate-200" />
                    {t('In Progress')}
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#2B62F6]" />
                    {t('Resolved')}
                  </span>
                </div>
                <a
                  href="#my-problems-list"
                  className="rounded-full border border-slate-200 px-3 py-1 text-[11px] font-semibold text-slate-600 hover:bg-slate-50 transition-colors"
                >
                  {t('See Details')}
                </a>
              </div>
            </div>

            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={monthlySeries} margin={{ top: 12, right: 12, left: -20, bottom: 0 }} barSize={36}>
                  <defs>
                    <linearGradient id="barBlueGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#2B62F6" />
                      <stop offset="100%" stopColor="#6B94FC" />
                    </linearGradient>
                  </defs>
                  <XAxis dataKey="month" tick={{ fontSize: 12, fill: '#64748B' }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#94A3B8' }} axisLine={false} tickLine={false} />
                  <Tooltip content={<CustomBarTooltip />} cursor={{ fill: 'rgba(43, 98, 246, 0.04)' }} />
                  <ReferenceLine
                    y={Math.ceil(maxMonthlyVal / 2)}
                    stroke="#94A3B8"
                    strokeDasharray="4 4"
                    strokeOpacity={0.6}
                  />
                  <Bar dataKey="total" radius={[12, 12, 12, 12]}>
                    {monthlySeries.map((entry, idx) => (
                      <Cell
                        key={`cell-${idx}`}
                        fill={entry.resolved > 0 ? 'url(#barBlueGrad)' : '#EEF2F8'}
                        stroke={entry.resolved > 0 ? 'none' : '#E2E8F0'}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Right: Recent Reports Feed */}
          <div className="lg:col-span-3 rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)] flex flex-col justify-between">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-[15px] font-bold text-slate-800">{t('Recent Reports')}</h2>
              <a
                href="#my-problems-list"
                className="rounded-full border border-slate-200 px-3 py-1 text-[11px] font-semibold text-slate-600 hover:bg-slate-50 transition-colors"
              >
                {t('See Details')}
              </a>
            </div>

            {recentFeedItems.length === 0 ? (
              <div className="flex-1 flex flex-col items-center justify-center text-center py-6">
                <FileText className="h-8 w-8 text-slate-300 mb-2" />
                <p className="text-xs text-slate-400">{t('No reports submitted yet.')}</p>
              </div>
            ) : (
              <div className="space-y-3.5">
                {recentFeedItems.map((p) => {
                  const isResolved = ['implemented', 'closed'].includes(p.status);
                  const isCollab = ['proposal_submitted', 'in_collaboration'].includes(p.status);
                  return (
                    <Link
                      key={p.id}
                      to={`/problems/${p.id}`}
                      className="flex items-center gap-3 rounded-2xl p-2 -mx-2 hover:bg-slate-50 transition-colors group"
                    >
                      <div
                        className={`h-10 w-10 shrink-0 rounded-full flex items-center justify-center ${
                          isResolved
                            ? 'bg-emerald-50 text-emerald-600'
                            : isCollab
                            ? 'bg-amber-50 text-amber-600'
                            : 'bg-blue-50 text-[#2B62F6]'
                        }`}
                      >
                        {isResolved ? (
                          <CheckCircle2 className="h-5 w-5" />
                        ) : isCollab ? (
                          <Clock className="h-5 w-5" />
                        ) : (
                          <AlertCircle className="h-5 w-5" />
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="text-xs font-bold text-slate-800 truncate group-hover:text-[#2B62F6]">
                          {p.title}
                        </p>
                        <p className="text-[11px] text-slate-400 truncate">
                          {p.ai_category ? t(p.ai_category) : t('General')} • {new Date(p.created_at).toLocaleDateString()}
                        </p>
                      </div>
                    </Link>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Full My Problems Section */}
        <section id="my-problems-list" className="pt-2">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-bold text-slate-900">
              {t('My Problems')}
              <span className="ml-2 text-xs font-semibold text-slate-400">({filteredProblems.length})</span>
            </h2>
            {statusFilter !== 'all' || searchQuery ? (
              <button
                type="button"
                onClick={() => {
                  setStatusFilter('all');
                  setSearchQuery('');
                }}
                className="text-xs font-semibold text-[#2B62F6] hover:underline cursor-pointer"
              >
                {t('Reset filters')}
              </button>
            ) : null}
          </div>

          {loading ? (
            <ListSkeleton count={4} />
          ) : filteredProblems.length === 0 ? (
            <div className="rounded-3xl bg-white border border-slate-100 p-12 text-center shadow-[0_2px_12px_rgba(15,23,42,0.03)]">
              <p className="text-sm text-slate-500">
                {problems.length === 0
                  ? t("You haven't reported any problems yet.")
                  : t('No problems match your current filter.')}
              </p>
              {problems.length === 0 && (
                <Link to="/citizen/submit-problem" className="mt-4 inline-block">
                  <Button>{t('Report your first problem')}</Button>
                </Link>
              )}
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
              {filteredProblems.map((p) => (
                <div
                  key={p.id}
                  className="rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)] hover:shadow-md transition-shadow flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <Link
                        to={`/problems/${p.id}`}
                        className="font-bold text-slate-900 line-clamp-2 hover:text-[#2B62F6] transition-colors"
                      >
                        {p.title}
                      </Link>
                      <StatusBadge status={p.status} route={p.route} size="sm" />
                    </div>
                    <p className="text-sm text-slate-500 mt-2 line-clamp-3">{p.description}</p>
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-100">
                    <div className="flex items-center justify-between text-xs text-slate-400">
                      <span>{new Date(p.created_at).toLocaleDateString()}</span>
                      <div className="flex items-center gap-2">
                        {p.ai_priority && <PriorityBadge priority={p.ai_priority} size="sm" />}
                        <ProblemDeleteButton
                          problemId={p.id}
                          canDelete={user?.id === p.submitter_id || user?.role === 'admin'}
                          onDeleted={fetchData}
                        />
                      </div>
                    </div>
                    {p.ai_category && (
                      <div className="mt-2.5">
                        <span className="inline-block text-[11px] font-semibold uppercase tracking-wide rounded-full bg-blue-50 text-[#2B62F6] px-2.5 py-0.5">
                          {t(p.ai_category)}
                        </span>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
