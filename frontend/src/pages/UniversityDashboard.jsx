import { useState, useEffect, useCallback, useMemo } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  PieChart,
  Pie,
  Cell,
} from 'recharts';
import {
  Users,
  FileText,
  ClipboardCheck,
  Compass,
  ChevronLeft,
  ChevronRight,
  Bell,
  Clock,
  FolderKanban,
  ArrowRight,
  LayoutDashboard,
  GraduationCap,
  Plus, BarChart3 } from 'lucide-react';
import Navbar from '../components/Navbar';
import { useAuth } from '../context/AuthContext';
import { problemsApi, teamsApi, proposalsApi, universitiesApi, industriesApi } from '../api/client';
import { Button, Card, StatusBadge, Alert, PageLoader, TextArea, Input, Select } from '../components/ui';
import { useTranslation } from 'react-i18next';
import { Panel as GPanel, Kpi as GKpi, BarRow as GBar, Empty as GEmpty } from '../components/gov/ui';
import { CHART as GCHART, INK as GINK, LIME as GLIME } from '../components/gov/theme';

const asData = (r) => (r && r.data !== undefined ? r.data : r);

function getGreeting(t) {
  const hour = new Date().getHours();
  if (hour < 12) return t('Good morning');
  if (hour < 17) return t('Good afternoon');
  return t('Good evening');
}

const SPARK_SERIES = {
  blue: [{ v: 2 }, { v: 4 }, { v: 3 }, { v: 6 }, { v: 5 }, { v: 8 }],
  green: [{ v: 1 }, { v: 3 }, { v: 2 }, { v: 5 }, { v: 4 }, { v: 7 }],
  purple: [{ v: 3 }, { v: 2 }, { v: 4 }, { v: 3 }, { v: 5 }, { v: 6 }],
  amber: [{ v: 2 }, { v: 3 }, { v: 4 }, { v: 3 }, { v: 6 }, { v: 5 }],
};

const AVATARS = ['/images/avatar-1.jpg', '/images/avatar-2.jpg', '/images/avatar-3.jpg'];

function MiniCalendar() {
  const [cursor, setCursor] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });
  const today = new Date();

  const year = cursor.getFullYear();
  const month = cursor.getMonth();
  const monthLabel = cursor.toLocaleDateString(undefined, { month: 'long', year: 'numeric' });
  const firstDay = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const prevMonthDays = new Date(year, month, 0).getDate();

  const cells = [];
  for (let i = firstDay - 1; i >= 0; i--) {
    cells.push({ day: prevMonthDays - i, current: false });
  }
  for (let d = 1; d <= daysInMonth; d++) {
    const isToday =
      d === today.getDate() && month === today.getMonth() && year === today.getFullYear();
    cells.push({ day: d, current: true, isToday });
  }
  while (cells.length % 7 !== 0) {
    cells.push({ day: cells.length - (firstDay + daysInMonth) + 1, current: false });
  }

  return (
    <div className="rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)]">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-bold text-slate-800">Calendar</h3>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setCursor(new Date(year, month - 1, 1))}
            className="h-7 w-7 rounded-full hover:bg-slate-100 flex items-center justify-center text-slate-500 cursor-pointer"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="text-xs font-bold text-slate-700 min-w-[96px] text-center">{monthLabel}</span>
          <button
            type="button"
            onClick={() => setCursor(new Date(year, month + 1, 1))}
            className="h-7 w-7 rounded-full hover:bg-slate-100 flex items-center justify-center text-slate-500 cursor-pointer"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="grid grid-cols-7 gap-1 text-center text-[10px] font-semibold text-slate-400 mb-2">
        {['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'].map((d) => (
          <div key={d}>{d}</div>
        ))}
      </div>
      <div className="grid grid-cols-7 gap-1 text-center text-xs">
        {cells.map((c, idx) => (
          <div
            key={idx}
            className={`h-7 w-7 mx-auto flex items-center justify-center rounded-full font-medium ${
              c.isToday
                ? 'bg-[#2B62F6] text-white font-bold shadow-sm'
                : c.current
                ? 'text-slate-700 hover:bg-slate-100'
                : 'text-slate-300'
            }`}
          >
            {c.day}
          </div>
        ))}
      </div>
    </div>
  );
}

export default function UniversityDashboard() {
  const { user, loading: authLoading } = useAuth();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [tab, setTab] = useState('overview');
  const [problems, setProblems] = useState([]);
  const [teams, setTeams] = useState([]);
  const [proposals, setProposals] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState(null);
  const [students, setStudents] = useState([]);
  const [universityId, setUniversityId] = useState(null);
  const [studentResults, setStudentResults] = useState([]);
  const [industries, setIndustries] = useState([]);
  const [bulkText, setBulkText] = useState('');
  const [sName, setSName] = useState('');
  const [sEmail, setSEmail] = useState('');
  const [sDept, setSDept] = useState('');
  const [sRoll, setSRoll] = useState('');
  const [sPw, setSPw] = useState('');
  const [uniName, setUniName] = useState('');
  const [uniRegNo, setUniRegNo] = useState('');
  const [uniDistrict, setUniDistrict] = useState('');
  const [uniState, setUniState] = useState('');
  const [creatingUni, setCreatingUni] = useState(false);
  const [forwardTargets, setForwardTargets] = useState({}); // proposalId -> industryId

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [p, tm, pr] = await Promise.all([
        problemsApi.list(),
        teamsApi.list(),
        proposalsApi.list(),
      ]);
      setProblems((asData(p) || []).filter((item) => item.status?.toLowerCase() !== 'duplicate'));
      setTeams(asData(tm) || []);
      setProposals(asData(pr) || []);
      if (user?.role === 'university_admin') {
        const mine = asData(await universitiesApi.mine()) || [];
        const uid = mine[0]?.id;
        setUniversityId(uid || null);
        if (uid) setStudents(asData(await universitiesApi.listStudents(uid)) || []);
      }
      setIndustries(asData(await industriesApi.list()) || []);
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to load dashboard.'));
    } finally {
      setLoading(false);
    }
  }, [user, t]);

  useEffect(() => {
    if (!authLoading) fetchData();
  }, [authLoading, fetchData]);

  const loadStudents = async () => {
    if (!universityId) return;
    try {
      setStudents(asData(await universitiesApi.listStudents(universityId)) || []);
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to load students.'));
    }
  };

  const addBulk = async () => {
    const lines = bulkText.split('\n').map((l) => l.trim()).filter(Boolean);
    const items = [];
    for (const line of lines) {
      const parts = line.split(',').map((x) => x.trim());
      if (parts.length < 4) continue;
      items.push({ name: parts[0], email: parts[1], department: parts[2], roll_number: parts[3] });
    }
    if (items.length === 0) {
      setError(t('Enter one student per line: Name, email, Department, Roll Number'));
      return;
    }
    try {
      const res = await universitiesApi.addStudentsBulk(universityId, { students: items });
      setStudentResults(asData(res) || []);
      setBulkText('');
      await loadStudents();
      setError('');
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to add students.'));
    }
  };

  const addSingle = async (e) => {
    e.preventDefault();
    if (!sName.trim() || !sEmail.trim() || !sDept.trim() || !sRoll.trim()) return;
    try {
      const res = await universitiesApi.addStudentsBulk(universityId, {
        students: [{ name: sName, email: sEmail, department: sDept, roll_number: sRoll, password: sPw || undefined }],
      });
      setStudentResults(asData(res) || []);
      setSName('');
      setSEmail('');
      setSDept('');
      setSRoll('');
      setSPw('');
      await loadStudents();
      setError('');
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to add student.'));
    }
  };

  const createInstitute = async (e) => {
    e.preventDefault();
    if (!uniName.trim()) return;
    setCreatingUni(true);
    try {
      const uni = asData(
        await universitiesApi.create({
          name: uniName.trim(),
          registration_no: uniRegNo.trim() || undefined,
          district: uniDistrict.trim() || undefined,
          state: uniState.trim() || undefined,
        })
      );
      setUniName('');
      setUniRegNo('');
      setUniDistrict('');
      setUniState('');
      setUniversityId(uni.id);
      setStudents(asData(await universitiesApi.listStudents(uni.id)) || []);
      setError('');
    } catch (e2) {
      setError(e2.response?.data?.detail || t('Failed to create institute.'));
    } finally {
      setCreatingUni(false);
    }
  };

  const handleApprove = async (id) => {
    setBusyId(id);
    try {
      await proposalsApi.approve(id);
      setProposals((prev) => prev.map((x) => (x.id === id ? { ...x, status: 'accepted' } : x)));
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to approve proposal.'));
    } finally {
      setBusyId(null);
    }
  };

  const handleForward = async (id) => {
    const industryId = forwardTargets[id];
    setBusyId(`fwd:${id}`);
    try {
      await proposalsApi.forward(id, { industry_id: industryId || undefined });
      setProposals((prev) => prev.map((x) => (x.id === id ? { ...x, status: 'forwarded' } : x)));
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to forward proposal.'));
    } finally {
      setBusyId(null);
    }
  };

  const handleFormTeam = () => {
    navigate('/university/teams/new');
  };

  const reviewQueue = useMemo(
    () => proposals.filter((p) => p.status === 'submitted' || p.status === 'accepted'),
    [proposals]
  );

  const openProblemsCount = useMemo(
    () => problems.filter((p) => ['open', 'validated', 'in_review'].includes(p.status)).length,
    [problems]
  );

  const proposalStats = useMemo(() => {
    const total = proposals.length;
    const accepted = proposals.filter((p) => p.status === 'accepted').length;
    const forwarded = proposals.filter((p) => p.status === 'forwarded').length;
    const submitted = proposals.filter((p) => p.status === 'submitted').length;
    const pct = total > 0 ? Math.round(((accepted + forwarded) / total) * 100) : 0;
    return { total, accepted, forwarded, submitted, pct };
  }, [proposals]);

  const categoryChartData = useMemo(() => {
    const counts = {};
    problems.forEach((p) => {
      const cat = (p.ai_category || 'General').split(/[/_ ]/)[0];
      if (!counts[cat]) counts[cat] = { name: cat, total: 0, open: 0 };
      counts[cat].total += 1;
      if (['open', 'validated', 'in_review'].includes(p.status)) counts[cat].open += 1;
    });
    const list = Object.values(counts).slice(0, 5);
    return list.length > 0
      ? list
      : [
          { name: 'Infra', total: 4, open: 2 },
          { name: 'Water', total: 3, open: 2 },
          { name: 'Health', total: 2, open: 1 },
        ];
  }, [problems]);

  const collaboratorHighlights = useMemo(() => {
    if (students.length > 0) {
      return students.slice(0, 3).map((s, idx) => ({
        name: s.name,
        subtitle: `${s.department || 'Research'} · ${s.roll_number || 'Member'}`,
        badge: s.is_email_verified ? t('Active') : t('Pending'),
        tone: s.is_email_verified ? 'emerald' : 'amber',
        avatar: AVATARS[idx % AVATARS.length],
      }));
    }
    return [
      {
        name: user?.name || t('Faculty Lead'),
        subtitle: t('Civic Innovation Mentor'),
        badge: t('Lead'),
        tone: 'blue',
        avatar: AVATARS[2],
      },
      {
        name: t('Student Research Team'),
        subtitle: t('Solution Prototyping'),
        badge: t('Active'),
        tone: 'emerald',
        avatar: AVATARS[0],
      },
      {
        name: t('Community Liaison'),
        subtitle: t('Field Validation'),
        badge: t('Ready'),
        tone: 'amber',
        avatar: AVATARS[1],
      },
    ];
  }, [students, user, t]);

  if (authLoading || loading) return <PageLoader />;
  if (!['university_admin', 'student', 'faculty'].includes(user?.role)) return <PageLoader />;

  const tabs = [
    { id: 'overview', label: t('Dashboard'), icon: LayoutDashboard },
    { id: 'insights', label: t('Insights'), icon: BarChart3 },
    { id: 'problems', label: t('Problem Feed'), icon: Compass },
    { id: 'teams', label: t('My Teams'), icon: Users },
    { id: 'proposals', label: t('My Proposals'), icon: FileText },
    { id: 'approvals', label: t('Review & Forward'), icon: ClipboardCheck },
    ...(user?.role === 'university_admin' ? [
      { id: 'students', label: t('Students'), icon: GraduationCap },
    ] : []),
  ];

  const firstName = user?.name?.split(' ')[0] || t('Innovator');
  const donutData = [
    { name: 'Completed', value: Math.max(1, proposalStats.accepted + proposalStats.forwarded) },
    { name: 'Remaining', value: Math.max(0, proposalStats.total - (proposalStats.accepted + proposalStats.forwarded)) || (proposalStats.total === 0 ? 1 : 0) },
  ];

  const scrollToTabs = (nextTab) => {
    if (nextTab) setTab(nextTab);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div className="min-h-screen bg-[#F5F7FB]">
      <Navbar />

      <main className="mx-auto max-w-[1360px] px-4 sm:px-6 lg:px-8 py-6">
        {/* Light-blue pill tab bar */}
        <div className="mb-6 rounded-3xl bg-gradient-to-r from-[#DCEAFF] via-[#E4EFFF] to-[#EDF4FF] border border-blue-100/90 p-2 shadow-[0_2px_12px_rgba(43,98,246,0.06)]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 flex-1">
              {tabs.map((tb) => {
                const Icon = tb.icon;
                const active = tab === tb.id;
                return (
                  <button
                    key={tb.id}
                    type="button"
                    onClick={() => setTab(tb.id)}
                    className={`inline-flex items-center justify-center gap-2 rounded-full px-4 py-2 text-xs font-semibold transition-all cursor-pointer ${
                      active
                        ? 'bg-white text-slate-900 shadow-[0_2px_8px_rgba(15,23,42,0.08)]'
                        : 'bg-white/60 text-slate-700 hover:bg-white hover:text-slate-900'
                    }`}
                  >
                    <Icon className={`h-3.5 w-3.5 ${active ? 'text-[#2B62F6]' : 'text-slate-500'}`} />
                    <span>{tb.label}</span>
                    {tb.id === 'approvals' && reviewQueue.length > 0 && (
                      <span className="ml-0.5 rounded-full bg-rose-500 text-white text-[10px] px-1.5 py-0.5">
                        {reviewQueue.length}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
            <button
              type="button"
              onClick={handleFormTeam}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#2B62F6] hover:bg-[#1E50D8] text-white text-xs font-semibold px-5 py-2 shadow-[0_2px_10px_rgba(43,98,246,0.25)] transition-colors cursor-pointer shrink-0"
            >
              <Plus className="h-3.5 w-3.5" />
              {t('Form Team')}
            </button>
          </div>
        </div>

        {error && <Alert variant="danger" className="mb-5">{error}</Alert>}

        {user?.role === 'university_admin' && !universityId && (
          <Alert variant="warning" className="mb-5">
            <span className="font-semibold">{t('Complete your workspace setup:')}</span>{' '}
            {t('register your institute to unlock teams, students and proposals.')}{' '}
            <button type="button" onClick={() => scrollToTabs('problems')} className="font-semibold text-primary hover:underline cursor-pointer">
              {t('Set up now →')}
            </button>
          </Alert>
        )}

        {tab === 'insights' ? (
          <UniInsights problems={problems} teams={teams} proposals={proposals} students={students} role={user?.role} t={t} />
        ) : tab === 'overview' ? (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 xl:items-start">
          {/* LEFT 9 COLS (independently scrollable in Dashboard tab) */}
          <div className="xl:col-span-9 space-y-5 xl:max-h-[calc(100vh-150px)] xl:overflow-y-auto no-scrollbar">
            {/* Hero Banner + 2 Action Cards */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              {/* Hero Welcome Card */}
              <div className="lg:col-span-8 rounded-3xl bg-gradient-to-r from-[#EBF2FF] via-[#F4F8FF] to-white border border-blue-100/80 p-5 sm:p-6 shadow-[0_2px_12px_rgba(15,23,42,0.03)] flex flex-col sm:flex-row items-center gap-5 overflow-hidden">
                <div className="h-44 w-40 shrink-0 rounded-2xl overflow-hidden bg-white/70 border border-blue-100 shadow-sm">
                  <img
                    src="/images/university-hero.jpg"
                    alt={t('University Mentor')}
                    className="h-full w-full object-cover object-top"
                  />
                </div>
                <div className="flex-1 text-center sm:text-left">
                  <h2 className="text-2xl font-extrabold text-slate-900">
                    {getGreeting(t)}, {firstName}! 👋
                  </h2>
                  <p className="text-sm text-slate-500 mt-1">
                    {t('Empower minds. Build civic solutions.')}
                  </p>
                  <p className="text-sm text-slate-600 mt-3">
                    {t('You have')}{' '}
                    <span className="font-bold text-[#2B62F6]">{openProblemsCount} {t('open problems')}</span>{' '}
                    {t('and')}{' '}
                    <span className="font-bold text-[#2B62F6]">{reviewQueue.length} {t('pending reviews')}</span>.
                  </p>
                  <div className="mt-4 flex flex-wrap justify-center sm:justify-start gap-2.5">
                    <button
                      type="button"
                      onClick={() => scrollToTabs('problems')}
                      className="inline-flex items-center gap-2 rounded-xl bg-[#2B62F6] hover:bg-[#1E50D8] text-white text-xs font-semibold px-4 py-2.5 shadow-sm transition-colors cursor-pointer"
                    >
                      {t('View Open Problems')}
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </div>

              {/* Smart Reminders (replaces Team Builder & Proposal Studio) */}
              <div className="lg:col-span-4 rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)] flex flex-col justify-between">
                <h3 className="text-sm font-bold text-slate-800 mb-3">{t('Smart Reminders')}</h3>
                <div className="space-y-2.5">
                  <button
                    type="button"
                    onClick={() => scrollToTabs('approvals')}
                    className="w-full flex items-center justify-between gap-3 rounded-2xl bg-violet-50/70 p-3 text-left hover:bg-violet-50 transition-colors cursor-pointer"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div className="h-8 w-8 shrink-0 rounded-full bg-violet-100 text-violet-600 flex items-center justify-center">
                        <Clock className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-xs font-bold text-slate-800 truncate">{t('Pending Reviews')}</p>
                        <p className="text-[11px] text-slate-500 truncate">{reviewQueue.length} {t('proposals awaiting action')}</p>
                      </div>
                    </div>
                    <ArrowRight className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                  </button>

                  <button
                    type="button"
                    onClick={() => scrollToTabs('problems')}
                    className="w-full flex items-center justify-between gap-3 rounded-2xl bg-amber-50/70 p-3 text-left hover:bg-amber-50 transition-colors cursor-pointer"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div className="h-8 w-8 shrink-0 rounded-full bg-amber-100 text-amber-600 flex items-center justify-center">
                        <FolderKanban className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-xs font-bold text-slate-800 truncate">{t('Open Challenges')}</p>
                        <p className="text-[11px] text-slate-500 truncate">{openProblemsCount} {t('civic issues to tackle')}</p>
                      </div>
                    </div>
                    <ArrowRight className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                  </button>

                  <button
                    type="button"
                    onClick={handleFormTeam}
                    className="w-full flex items-center justify-between gap-3 rounded-2xl bg-emerald-50/70 p-3 text-left hover:bg-emerald-50 transition-colors cursor-pointer"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div className="h-8 w-8 shrink-0 rounded-full bg-emerald-100 text-emerald-600 flex items-center justify-center">
                        <Users className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-xs font-bold text-slate-800 truncate">{t('Form a New Team')}</p>
                        <p className="text-[11px] text-slate-500 truncate">{t('Assign students & faculty')}</p>
                      </div>
                    </div>
                    <ArrowRight className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                  </button>
                </div>
              </div>
            </div>

            {/* 4 KPI Stat Cards with Sparklines */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              {[
                { label: t('Open Problems'), value: openProblemsCount, sub: t('Ready for teams'), color: '#2B62F6', bg: 'bg-blue-50 text-[#2B62F6]', Icon: Compass, data: SPARK_SERIES.blue },
                { label: t('My Teams'), value: teams.length, sub: t('Active squads'), color: '#10B981', bg: 'bg-emerald-50 text-emerald-600', Icon: Users, data: SPARK_SERIES.green },
                { label: t('Proposals'), value: proposals.length, sub: t('Total submitted'), color: '#8B5CF6', bg: 'bg-violet-50 text-violet-600', Icon: FileText, data: SPARK_SERIES.purple },
                { label: t('Pending Reviews'), value: reviewQueue.length, sub: t('Needs action'), color: '#F59E0B', bg: 'bg-amber-50 text-amber-600', Icon: ClipboardCheck, data: SPARK_SERIES.amber },
              ].map((kpi) => (
                <div
                  key={kpi.label}
                  className="rounded-3xl bg-white border border-slate-100 p-4 shadow-[0_2px_12px_rgba(15,23,42,0.03)] flex flex-col justify-between"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-xs font-semibold text-slate-500">{kpi.label}</p>
                      <p className="text-2xl font-extrabold text-slate-900 mt-1">{kpi.value}</p>
                      <p className="text-[11px] text-slate-400 mt-0.5">{kpi.sub}</p>
                    </div>
                    <div className={`h-9 w-9 rounded-xl flex items-center justify-center ${kpi.bg}`}>
                      <kpi.Icon className="h-4 w-4" />
                    </div>
                  </div>
                  <div className="h-10 w-full mt-2">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={kpi.data}>
                        <Area type="monotone" dataKey="v" stroke={kpi.color} strokeWidth={2} fill={kpi.color} fillOpacity={0.08} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              ))}
            </div>

            {/* Middle Analytics & Collaborator Bento */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              {/* Left column: Upcoming Problems + Collaborator Highlights */}
              <div className="lg:col-span-5 space-y-5">
                {/* Priority Problems */}
                <div className="rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)]">
                  <div className="flex items-center justify-between mb-3">
                    <h3 className="text-sm font-bold text-slate-800">{t('Recent Civic Challenges')}</h3>
                    <button type="button" onClick={() => scrollToTabs('problems')} className="text-xs font-semibold text-[#2B62F6] hover:underline cursor-pointer">
                      {t('View All')}
                    </button>
                  </div>
                  <div className="space-y-3">
                    {problems.slice(0, 3).map((p) => {
                      const d = new Date(p.created_at);
                      return (
                        <Link key={p.id} to={`/problems/${p.id}`} className="flex items-center gap-3 group">
                          <div className="h-11 w-11 shrink-0 rounded-xl bg-blue-50 text-[#2B62F6] flex flex-col items-center justify-center leading-tight">
                            <span className="text-[9px] font-bold uppercase">
                              {d.toLocaleDateString(undefined, { month: 'short' })}
                            </span>
                            <span className="text-sm font-extrabold">{d.getDate()}</span>
                          </div>
                          <div className="min-w-0 flex-1">
                            <p className="text-xs font-bold text-slate-800 truncate group-hover:text-[#2B62F6]">{p.title}</p>
                            <p className="text-[11px] text-slate-400 truncate">
                              {p.ai_category ? t(p.ai_category) : t('General')} · {p.status}
                            </p>
                          </div>
                        </Link>
                      );
                    })}
                    {problems.length === 0 && (
                      <p className="text-xs text-slate-400 py-4 text-center">{t('No problems available yet.')}</p>
                    )}
                  </div>
                </div>

                {/* Team & Collaborator Highlights with Generated Person Avatars */}
                <div className="rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)]">
                  <div className="flex items-center justify-between mb-3">
                    <h3 className="text-sm font-bold text-slate-800">{t('Campus Collaborators')}</h3>
                    {user?.role === 'university_admin' && (
                      <button type="button" onClick={() => scrollToTabs('students')} className="text-xs font-semibold text-[#2B62F6] hover:underline cursor-pointer">
                        {t('View All')}
                      </button>
                    )}
                  </div>
                  <div className="space-y-3">
                    {collaboratorHighlights.map((person, idx) => (
                      <div key={idx} className="flex items-center justify-between gap-3">
                        <div className="flex items-center gap-3 min-w-0">
                          <img
                            src={person.avatar}
                            alt={person.name}
                            className="h-10 w-10 shrink-0 rounded-full object-cover border border-slate-200"
                          />
                          <div className="min-w-0">
                            <p className="text-xs font-bold text-slate-800 truncate">{person.name}</p>
                            <p className="text-[11px] text-slate-400 truncate">{person.subtitle}</p>
                          </div>
                        </div>
                        <span
                          className={`shrink-0 rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                            person.tone === 'emerald'
                              ? 'bg-emerald-50 text-emerald-600'
                              : person.tone === 'amber'
                              ? 'bg-amber-50 text-amber-600'
                              : 'bg-blue-50 text-[#2B62F6]'
                          }`}
                        >
                          {person.badge}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Right column: Proposal Progress Ring + Domain Bar Chart + Notifications */}
              <div className="lg:col-span-7 space-y-5">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                  {/* Proposal Status Donut */}
                  <div className="rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)]">
                    <div className="flex items-center justify-between mb-2">
                      <h3 className="text-sm font-bold text-slate-800">{t('Proposal Pipeline')}</h3>
                      <button type="button" onClick={() => scrollToTabs('proposals')} className="text-xs font-semibold text-[#2B62F6] hover:underline cursor-pointer">
                        {t('View All')}
                      </button>
                    </div>
                    <div className="flex items-center gap-4">
                      <div className="relative h-28 w-28 shrink-0">
                        <ResponsiveContainer width="100%" height="100%">
                          <PieChart>
                            <Pie data={donutData} dataKey="value" innerRadius={34} outerRadius={48} startAngle={90} endAngle={-270} stroke="none">
                              <Cell fill="#2B62F6" />
                              <Cell fill="#E2E8F0" />
                            </Pie>
                          </PieChart>
                        </ResponsiveContainer>
                        <div className="absolute inset-0 flex flex-col items-center justify-center">
                          <span className="text-lg font-extrabold text-slate-900">{proposalStats.pct}%</span>
                          <span className="text-[10px] text-slate-400">{t('Approved')}</span>
                        </div>
                      </div>
                      <div className="flex-1 space-y-1.5 text-xs">
                        <div className="flex justify-between"><span className="text-slate-500">{t('Total')}</span><span className="font-bold text-slate-800">{proposalStats.total}</span></div>
                        <div className="flex justify-between"><span className="text-slate-500">{t('Accepted')}</span><span className="font-bold text-emerald-600">{proposalStats.accepted}</span></div>
                        <div className="flex justify-between"><span className="text-slate-500">{t('Forwarded')}</span><span className="font-bold text-[#2B62F6]">{proposalStats.forwarded}</span></div>
                        <div className="flex justify-between"><span className="text-slate-500">{t('Pending')}</span><span className="font-bold text-amber-600">{proposalStats.submitted}</span></div>
                      </div>
                    </div>
                  </div>

                  {/* Category Overview Bar Chart */}
                  <div className="rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)]">
                    <div className="flex items-center justify-between mb-2">
                      <h3 className="text-sm font-bold text-slate-800">{t('Domain Overview')}</h3>
                      <span className="text-[11px] font-semibold text-slate-400">{t('By Category')}</span>
                    </div>
                    <div className="h-32 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={categoryChartData} margin={{ top: 6, right: 6, left: -26, bottom: 0 }}>
                          <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                          <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: '#94A3B8' }} axisLine={false} tickLine={false} />
                          <Tooltip />
                          <Bar dataKey="total" fill="#1E40AF" radius={[4, 4, 0, 0]} barSize={12} />
                          <Bar dataKey="open" fill="#60A5FA" radius={[4, 4, 0, 0]} barSize={12} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </div>

                {/* Notifications / Activity Card */}
                <div className="rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)]">
                  <div className="flex items-center justify-between mb-3">
                    <h3 className="text-sm font-bold text-slate-800">{t('Workspace Activity')}</h3>
                    <Link to="/notifications" className="text-xs font-semibold text-[#2B62F6] hover:underline">
                      {t('View All')}
                    </Link>
                  </div>
                  <div className="space-y-3">
                    {proposals.slice(0, 3).map((pr) => (
                      <Link key={pr.id} to={`/university/proposals/${pr.id}`} className="flex items-center justify-between gap-3 group">
                        <div className="flex items-center gap-3 min-w-0">
                          <div className="h-9 w-9 shrink-0 rounded-xl bg-blue-50 text-[#2B62F6] flex items-center justify-center">
                            <Bell className="h-4 w-4" />
                          </div>
                          <div className="min-w-0">
                            <p className="text-xs font-bold text-slate-800 truncate group-hover:text-[#2B62F6]">{pr.title}</p>
                            <p className="text-[11px] text-slate-400 truncate">
                              {t('Proposal status')}: {pr.status}
                            </p>
                          </div>
                        </div>
                        <StatusBadge status={pr.status} size="sm" />
                      </Link>
                    ))}
                    {proposals.length === 0 && (
                      <p className="text-xs text-slate-400 py-4 text-center">{t('No recent proposal activity.')}</p>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* RIGHT 3 COLS SIDEBAR (static) */}
          <div className="xl:col-span-3 space-y-5 xl:sticky xl:top-[92px]">
            <MiniCalendar />

            {/* Active Teams Schedule */}
            <div className="rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)]">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-bold text-slate-800">{t('Active Teams')}</h3>
                <button type="button" onClick={() => scrollToTabs('teams')} className="text-xs font-semibold text-[#2B62F6] hover:underline cursor-pointer">
                  {t('View All')}
                </button>
              </div>
              <div className="space-y-2.5">
                {teams.slice(0, 4).map((team, idx) => (
                  <Link
                    key={team.id}
                    to={`/university/teams/${team.id}`}
                    className={`flex items-center justify-between gap-2 rounded-2xl p-3 border transition-colors ${
                      idx === 0
                        ? 'bg-[#EFF5FF] border-blue-200'
                        : 'bg-slate-50/70 border-slate-100 hover:border-slate-200'
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-bold text-slate-800 truncate">{team.name}</p>
                      <p className="text-[11px] text-slate-400 truncate">
                        {t('Problem #{{id}}', { id: team.problem_id })}
                      </p>
                    </div>
                    {idx === 0 && (
                      <span className="shrink-0 rounded-full bg-[#2B62F6] text-white text-[10px] font-bold px-2 py-0.5">
                        {t('Active')}
                      </span>
                    )}
                  </Link>
                ))}
                {teams.length === 0 && (
                  <p className="text-xs text-slate-400 py-3 text-center">{t('No teams formed yet.')}</p>
                )}
              </div>
            </div>
          </div>
        </div>
        ) : (
          <section className="pt-1">

          {tab === 'problems' ? (
            <>
              {user?.role === 'university_admin' && !universityId && (
                <Card className="mb-6">
                  <h2 className="font-bold text-primary-navy mb-1">{t('Create your institute')}</h2>
                  <p className="text-sm text-ink-soft mb-4">
                    {t('As SPOC, register your institution once to start adding students, forming teams and submitting proposals.')}
                  </p>
                  <form onSubmit={createInstitute} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <Input label={t('Institute Name *')} value={uniName} onChange={(e) => setUniName(e.target.value)} placeholder={t('e.g. Jharkhand Technical University')} required />
                    <Input label={t('Registration No. (optional)')} value={uniRegNo} onChange={(e) => setUniRegNo(e.target.value)} />
                    <Input label={t('District (optional)')} value={uniDistrict} onChange={(e) => setUniDistrict(e.target.value)} placeholder={t('Used to surface nearby problems')} />
                    <Input label={t('State (optional)')} value={uniState} onChange={(e) => setUniState(e.target.value)} />
                    <div className="flex items-end sm:col-span-2">
                      <Button type="submit" size="sm" loading={creatingUni}>{t('Create Institute')}</Button>
                    </div>
                  </form>
                </Card>
              )}
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
                {problems.map((p) => (
                  <Link key={p.id} to={`/problems/${p.id}`} className="group block h-full">
                    <div className="h-full rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)] hover:shadow-[0_12px_28px_rgba(43,98,246,0.09)] hover:border-blue-200/80 transition-all duration-200 flex flex-col justify-between">
                      <div>
                        <div className="flex items-center justify-between gap-2 mb-3">
                          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide rounded-full bg-[#EFF5FF] text-[#2B62F6] px-2.5 py-1">
                            <span className="h-1.5 w-1.5 rounded-full bg-[#2B62F6]" />
                            {p.ai_category ? t(p.ai_category) : t('General')}
                          </span>
                          <StatusBadge status={p.status} size="sm" />
                        </div>
                        <h3 className="text-[15px] font-bold text-slate-900 group-hover:text-[#2B62F6] transition-colors line-clamp-2 leading-snug">
                          {p.title}
                        </h3>
                        <p className="text-xs leading-relaxed text-slate-500 mt-2 line-clamp-3">
                          {p.description}
                        </p>
                      </div>

                      <div className="mt-4 pt-3.5 border-t border-slate-100 flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 text-[11px] text-slate-400 font-medium">
                          <span>
                            {new Date(p.created_at).toLocaleDateString(undefined, {
                              day: 'numeric',
                              month: 'short',
                              year: 'numeric',
                            })}
                          </span>
                          {p.ai_priority && (
                            <span className="rounded-full bg-slate-100 text-slate-600 px-2 py-0.5 text-[10px] font-semibold uppercase">
                              {t(p.ai_priority)}
                            </span>
                          )}
                        </div>
                        <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#2B62F6] group-hover:translate-x-0.5 transition-transform">
                          {t('Explore')}
                          <ArrowRight className="h-3.5 w-3.5" />
                        </span>
                      </div>
                    </div>
                  </Link>
                ))}
              </div>
            </>
          ) : tab === 'teams' ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {teams.map((team) => (
                <Link key={team.id} to={`/university/teams/${team.id}`}>
                  <Card hover className="rounded-3xl">
                    <h3 className="font-bold text-primary-navy">{team.name}</h3>
                    <p className="text-xs text-ink-muted mt-1">{t('Problem: {{id}}', { id: team.problem_id })}</p>
                  </Card>
                </Link>
              ))}
              {teams.length === 0 && <Card className="text-center py-12 text-ink-soft rounded-3xl">{t('No teams yet.')}</Card>}
            </div>
          ) : tab === 'proposals' ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {proposals.map((pr) => (
                <Link key={pr.id} to={`/university/proposals/${pr.id}`}>
                  <Card hover className="rounded-3xl">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-bold text-primary-navy line-clamp-2">{pr.title}</h3>
                      <StatusBadge status={pr.status} size="sm" />
                    </div>
                    <p className="text-xs text-ink-muted mt-1">{t('Problem: {{id}}', { id: pr.problem_id })}</p>
                  </Card>
                </Link>
              ))}
              {proposals.length === 0 && <Card className="text-center py-12 text-ink-soft rounded-3xl">{t('No proposals yet.')}</Card>}
            </div>
          ) : tab === 'students' ? (
            <div className="space-y-6">
              {!universityId && (
                <Card className="text-center py-12 rounded-3xl">
                  <p className="text-ink-soft">{t('Register your institute to start managing students.')}</p>
                  <Button size="sm" className="mt-4" onClick={() => setTab('problems')}>{t('Complete workspace setup')}</Button>
                </Card>
              )}
              {universityId && (
                <>
                  <Card className="rounded-3xl">
                    <h2 className="font-bold text-primary-navy mb-3">{t('Students ({{count}})', { count: students.length })}</h2>
                    {students.length === 0 ? (
                      <p className="text-ink-soft">{t('No students added yet.')}</p>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                          <thead>
                            <tr className="text-left text-ink-muted border-b border-line">
                              <th className="py-2">{t('Name')}</th>
                              <th>{t('Email')}</th>
                              <th>{t('Department')}</th>
                              <th>{t('Roll No.')}</th>
                              <th>{t('Verified')}</th>
                            </tr>
                          </thead>
                          <tbody>
                            {students.map((s) => (
                              <tr key={s.id} className="border-b border-line">
                                <td className="py-2 font-semibold text-primary-navy">{s.name}</td>
                                <td>{s.email}</td>
                                <td>{s.department || '—'}</td>
                                <td>{s.roll_number || '—'}</td>
                                <td>{s.is_email_verified ? t('Yes') : t('No')}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </Card>

                  <Card className="rounded-3xl">
                    <h2 className="font-bold text-primary-navy mb-1">{t('Add Students in Bulk')}</h2>
                    <p className="text-xs text-ink-muted mb-3">
                      {t('One student per line:')} <span className="font-mono">Full Name, email, Department, Roll Number</span>
                    </p>
                    <TextArea rows={5} value={bulkText} onChange={(e) => setBulkText(e.target.value)} placeholder={"Alice, alice@uni.edu, CSE, 21CS01\nBob, bob@uni.edu, ECE, 21EC02"} />
                    <div className="mt-3">
                      <Button size="sm" onClick={addBulk}>{t('Add Students')}</Button>
                    </div>
                  </Card>

                  <Card className="rounded-3xl">
                    <h2 className="font-bold text-primary-navy mb-3">{t('Add a Single Student')}</h2>
                    <form onSubmit={addSingle} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <Input label={t('Name')} value={sName} onChange={(e) => setSName(e.target.value)} required />
                      <Input label={t('Email')} type="email" value={sEmail} onChange={(e) => setSEmail(e.target.value)} required />
                      <Input label={t('Department')} value={sDept} onChange={(e) => setSDept(e.target.value)} required />
                      <Input label={t('Roll Number')} value={sRoll} onChange={(e) => setSRoll(e.target.value)} required />
                      <Input label={t('Password (optional)')} value={sPw} onChange={(e) => setSPw(e.target.value)} placeholder={t('auto-generated if blank')} />
                      <div className="flex items-end">
                        <Button type="submit" size="sm">{t('Add Student')}</Button>
                      </div>
                    </form>
                  </Card>

                  {studentResults.length > 0 && (
                    <Card className="rounded-3xl">
                      <h2 className="font-bold text-primary-navy mb-3">{t('Created Credentials')}</h2>
                      <p className="text-xs text-ink-muted mb-2">{t('Share these with students — passwords are shown only once.')}</p>
                      <div className="space-y-1 text-sm">
                        {studentResults.map((r, i) => (
                          <div key={i} className="border-b border-line pb-1">
                            <span className="font-semibold">{r.email}</span> — {r.status === 'created' ? t('password: {{password}}', { password: r.password }) : r.reason}
                          </div>
                        ))}
                      </div>
                    </Card>
                  )}
                </>
              )}
            </div>
          ) : (
            <div className="space-y-4">
              {reviewQueue.map((pr) => (
                <Card key={pr.id} className="flex items-center justify-between gap-4 rounded-3xl">
                  <div className="min-w-0">
                    <Link to={`/university/proposals/${pr.id}`} className="font-bold text-primary-navy hover:underline line-clamp-2">{pr.title}</Link>
                    <p className="text-xs text-ink-muted mt-1">{t('Problem: {{id}}', { id: pr.problem_id })} · <StatusBadge status={pr.status} size="sm" /></p>
                  </div>
                  <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 shrink-0">
                    {pr.status === 'submitted' && pr.author_id !== user?.id && (
                      <Button size="sm" onClick={() => handleApprove(pr.id)} loading={busyId === pr.id}>{t('Approve')}</Button>
                    )}
                    <Select
                      className="w-full sm:w-56"
                      value={forwardTargets[pr.id] || ''}
                      onChange={(e) => setForwardTargets((prev) => ({ ...prev, [pr.id]: e.target.value }))}
                      options={[
                        { value: '', label: t('Forward to all industries') },
                        ...industries.map((ind) => ({ value: ind.id, label: ind.name })),
                      ]}
                    />
                    <Button size="sm" variant="secondary" onClick={() => handleForward(pr.id)} loading={busyId === `fwd:${pr.id}`}>
                      {t('Forward to Industry')}
                    </Button>
                  </div>
                </Card>
              ))}
              {reviewQueue.length === 0 && <Card className="text-center py-12 text-ink-soft rounded-3xl">{t('No proposals awaiting review.')}</Card>}
            </div>
          )}
        </section>
        )}
      </main>
    </div>
  );
}


/** Deeper numbers for the workspace, computed from what the dashboard already loaded. */
function UniInsights({ problems, teams, proposals, students, role, t }) {
  const tally = (rows, f) => rows.reduce((m, r) => { const k = f(r) || 'unknown'; m[k] = (m[k] || 0) + 1; return m; }, {});
  const status = tally(proposals, (p) => p.status);
  const cats = tally(problems, (p) => p.ai_category);
  const months = tally(proposals, (p) => (p.created_at ? String(p.created_at).slice(0, 7) : null));
  const sorted = (o) => Object.entries(o).sort((a, b) => b[1] - a[1]);
  const max = (o) => Math.max(1, ...Object.values(o));
  const approved = proposals.filter((p) => ['accepted', 'forwarded'].includes(p.status)).length;
  const rate = proposals.length ? Math.round((approved / proposals.length) * 100) : 0;
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <GKpi label={t('Problems you can work on')} value={problems.length} Icon={Compass} tone="violet" />
        <GKpi label={t('Teams')} value={teams.length} Icon={Users} tone="blue" />
        <GKpi label={t('Proposals')} value={proposals.length} sub={`${rate}% ${t('approved')}`} Icon={FileText} tone="green" />
        {role === 'university_admin' ? <GKpi label={t('Students')} value={students.length} Icon={GraduationCap} tone="orange" /> : <GKpi label={t('Approved')} value={approved} Icon={ClipboardCheck} tone="orange" />}
      </div>
      <div className="grid gap-5 xl:grid-cols-3">
        <div className="rounded-3xl p-6 text-white" style={{ backgroundColor: GINK }}>
          <div className="text-xs font-bold uppercase tracking-wide text-slate-400">{t('Approval rate')}</div>
          <div className="mt-2 text-5xl font-extrabold" style={{ color: GLIME }}>{rate}%</div>
          <div className="mt-1 text-sm text-slate-300">{approved} {t('of')} {proposals.length} {t('proposals accepted or forwarded')}</div>
        </div>
        <GPanel title={t('Proposals by status')} scroll={260}>
          <div className="space-y-3">{sorted(status).map(([k, n], i) => <GBar key={k} label={k.replace(/_/g, ' ')} value={n} max={max(status)} color={GCHART[i % GCHART.length]} />)}{proposals.length === 0 && <GEmpty>{t('No proposals yet.')}</GEmpty>}</div>
        </GPanel>
        <GPanel title={t('Proposals per month')} scroll={260}>
          <div className="space-y-3">{Object.entries(months).sort().map(([k, n], i) => <GBar key={k} label={k} value={n} max={max(months)} color={GCHART[(i + 2) % GCHART.length]} />)}{proposals.length === 0 && <GEmpty>{t('No proposals yet.')}</GEmpty>}</div>
        </GPanel>
      </div>
      <GPanel title={t('Problem feed by category')} scroll={360}>
        <div className="grid gap-x-8 gap-y-3 md:grid-cols-2">{sorted(cats).map(([k, n], i) => <GBar key={k} label={k === 'unknown' ? 'Uncategorised' : k} value={n} max={max(cats)} color={GCHART[i % GCHART.length]} />)}{problems.length === 0 && <GEmpty>{t('Nothing yet.')}</GEmpty>}</div>
      </GPanel>
    </div>
  );
}
