import { useState, useEffect, useCallback } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import Navbar from '../components/Navbar';
import { useAuth } from '../context/AuthContext';
import { problemsApi, industriesApi, collaborationsApi } from '../api/client';
import { Button, Card, Input, Select, StatusBadge, Alert, PageLoader } from '../components/ui';
import DomainMultiSelect from '../components/DomainMultiSelect';
import { useTranslation } from 'react-i18next';
import { Briefcase, Handshake, Lightbulb, Target } from 'lucide-react';
import { ResponsiveContainer, AreaChart, Area, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts';
import { Panel, Kpi, Tabs, BarRow, Empty } from '../components/gov/ui';
import { CHART, INK, LIME } from '../components/gov/theme';

const asData = (r) => (r && r.data !== undefined ? r.data : r);
const INDUSTRY_TYPES = [
  { value: 'startup', label: 'Startup' },
  { value: 'msme', label: 'MSME' },
  { value: 'corporate', label: 'Corporate' },
  { value: 'csr', label: 'CSR Arm' },
  { value: 'research_institution', label: 'Research Institution' },
  { value: 'innovation_hub', label: 'Innovation Hub' },
  { value: 'ngo', label: 'NGO' },
];

export default function IndustryDashboard() {
  const { user } = useAuth();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [industry, setIndustry] = useState(null);
  const [proposals, setProposals] = useState([]);
  const [collaborations, setCollaborations] = useState([]);
  const [problems, setProblems] = useState([]);
  const [tags, setTags] = useState([]);
  const [tab, setTab] = useState('overview');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [createStep, setCreateStep] = useState('details'); // details | domains
  const [newName, setNewName] = useState('');
  const [newType, setNewType] = useState('startup');
  const [newDomains, setNewDomains] = useState([]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const inds = asData(await industriesApi.mine()) || [];
      const myInd = inds[0];
      setIndustry(myInd || null);
      const [pr, col, p] = await Promise.all([
        myInd ? industriesApi.proposals(myInd.id) : Promise.resolve([]),
        collaborationsApi.list(),
        problemsApi.list(),
      ]);
      setProposals(asData(pr) || []);
      const allCol = asData(col) || [];
      setCollaborations(allCol);
      setProblems(asData(p) || []);
      setTags(myInd?.domain_tags || []);
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to load dashboard.'));
    } finally {
      setLoading(false);
    }
  }, []);

  // eslint-disable-next-line react/set-state-in-effect -- initial server data fetch on mount
  useEffect(() => { load(); }, [load]);

  const expressInterest = async (proposalId) => {
    if (!industry) { setError(t('Create your industry profile first.')); return; }
    setBusy(true);
    try {
      const res = await collaborationsApi.create({ proposal_id: proposalId, industry_id: industry.id, notes: '' });
      navigate(`/industry/collaborations/${asData(res).id}`);
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to express interest.'));
    } finally {
      setBusy(false);
    }
  };

  const saveTags = async () => {
    if (!industry) return;
    setBusy(true);
    try {
      await industriesApi.update(industry.id, { domain_tags: tags });
      setError('');
      await load();
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to save profile.'));
    } finally {
      setBusy(false);
    }
  };

  const createIndustry = async () => {
    if (!newName.trim()) { setError(t('Please enter your organisation name.')); return; }
    if (newDomains.length === 0) { setError(t('Please select at least one domain of interest.')); return; }
    setBusy(true);
    try {
      await industriesApi.create({ name: newName, type: newType, domain_tags: newDomains });
      setError('');
      await load();
      setCreateStep('details');
      setNewName(''); setNewType('startup'); setNewDomains([]);
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to create industry profile.'));
    } finally {
      setBusy(false);
    }
  };

  if (user?.role !== 'industry') return <PageLoader />;
  if (loading) return <PageLoader />;

  const tabs = [
    { id: 'overview', label: t('Overview') },
    { id: 'insights', label: t('Insights') },
    { id: 'proposals', label: t('Posted Proposals') },
    { id: 'collab', label: t('My Collaborations') },
    { id: 'feed', label: t('Government Posts') },
    { id: 'profile', label: t('Profile') },
  ];

  return (
    <div className="min-h-screen bg-bg-soft">
      <Navbar />
      <main className="mx-auto max-w-[1280px] px-4 sm:px-6 lg:px-8 py-8">
        <div className="mb-6">
          <h1 className="gov-dup-title text-2xl font-extrabold text-primary-navy">{t("Industry Portal")}</h1>
          <p className="text-ink-soft mt-1">{t('Discover civic solutions and co-fund impact.')}</p>
        </div>

        {error && <Alert variant="danger" className="mb-6">{error}</Alert>}

        <Tabs
          className="mb-6"
          tabs={tabs.map((tb) => ({ key: tb.id, label: tb.label, count: tb.id === 'collab' && collaborations.length ? collaborations.length : undefined }))}
          tab={tab} onTab={setTab}
        />

        {(tab === 'overview' || tab === 'insights') && (
          <IndustryInsights mode={tab} industry={industry} proposals={proposals} collaborations={collaborations} problems={problems} tags={tags} setTab={setTab} t={t} />
        )}

        {tab === 'proposals' && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {proposals.map((pr) => (
              <Card key={pr.id} hover>
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-bold text-primary-navy line-clamp-2">{pr.title}</h3>
                  <StatusBadge status={pr.status} size="sm" />
                </div>
                <p className="text-sm text-ink-soft mt-2 line-clamp-3">{pr.description}</p>
                {pr.estimated_budget != null && (
                  <p className="text-xs text-ink-muted mt-1">{t('Budget: {{budget}}', { budget: pr.estimated_budget })}</p>
                )}
                <Button size="sm" className="mt-3" loading={busy} onClick={() => expressInterest(pr.id)}>
                  {t('Express Interest')}
                </Button>
              </Card>
            ))}
            {proposals.length === 0 && <Card className="text-center py-12 text-ink-soft">{t('No proposals posted yet.')}</Card>}
          </div>
        )}

        {tab === 'collab' && (
          <div className="space-y-4">
            {collaborations.map((c) => (
              <Link key={c.id} to={`/industry/collaborations/${c.id}`}>
                <Card hover className="flex items-center justify-between gap-4">
                  <div>
                    <p className="font-bold text-primary-navy">{t('Collaboration')}</p>
                    <p className="text-xs text-ink-muted mt-1">{t('Proposal: {{id}}', { id: c.proposal_id })}</p>
                  </div>
                  <StatusBadge status={c.stage} size="sm" />
                </Card>
              </Link>
            ))}
            {collaborations.length === 0 && <Card className="text-center py-12 text-ink-soft">{t('No collaborations yet.')}</Card>}
          </div>
        )}

        {tab === 'feed' && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {problems.map((p) => (
              <Link key={p.id} to={`/problems/${p.id}`}>
                <Card hover>
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-bold text-primary-navy line-clamp-2">{p.title}</h3>
                    <StatusBadge status={p.status} size="sm" />
                  </div>
                  <p className="text-sm text-ink-soft mt-2 line-clamp-3">{p.description}</p>
                  <p className="mt-3 text-xs text-ink-muted">{t('Teams: {{n}}', { n: p.team_count })}</p>
                </Card>
              </Link>
            ))}
            {problems.length === 0 && <Card className="text-center py-12 text-ink-soft">{t('No government posts for industry yet.')}</Card>}
          </div>
        )}

        {tab === 'profile' && (
          <div className="max-w-2xl space-y-6">
            {industry ? (
              <Card>
                <h2 className="font-bold text-primary-navy mb-1">{t('Industry Profile')}</h2>
                <p className="text-sm text-ink-soft mb-4">{t('Name:')} <span className="font-semibold text-primary-navy">{industry.name}</span> · {t('Type:')} {industry.type}</p>
                <label className="block text-sm font-semibold text-ink mb-2">{t('Domains of Interest')}</label>
                <DomainMultiSelect selected={tags} onChange={setTags} />
                <div className="mt-4">
                  <Button size="sm" loading={busy} onClick={saveTags}>{t('Save Domains')}</Button>
                </div>
              </Card>
            ) : (
              <Card>
                <h2 className="font-bold text-primary-navy mb-1">{t('Create your industry profile')}</h2>
                <p className="text-sm text-ink-soft mb-4">
                  {t('Step')} {createStep === 'details' ? t('1 of 2') : t('2 of 2')}:{' '}
                  {createStep === 'details' ? t('Organisation details') : t('Select domains of interest')}
                </p>

                {createStep === 'details' ? (
                  <div className="space-y-4">
                    <Input label={t('Organisation Name')} value={newName} onChange={(e) => setNewName(e.target.value)} placeholder={t('e.g. Acme CleanTech')} />
                    <Select
                      label={t('Organisation Type')}
                      value={newType}
                      onChange={(e) => setNewType(e.target.value)}
                      options={INDUSTRY_TYPES.map((o) => ({ value: o.value, label: t(o.label) }))}
                    />
                    <div className="flex justify-end">
                      <Button size="sm" onClick={() => setCreateStep('domains')} disabled={!newName.trim()}>{t('Next')}</Button>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-4">
                    <label className="block text-sm font-semibold text-ink mb-2">{t('Select all domains you are interested in')}</label>
                    <DomainMultiSelect selected={newDomains} onChange={setNewDomains} />
                    <div className="flex justify-between">
                      <Button size="sm" variant="secondary" onClick={() => setCreateStep('details')}>{t('Back')}</Button>
                      <Button size="sm" loading={busy} onClick={createIndustry}>{t('Create Profile')}</Button>
                    </div>
                  </div>
                )}
              </Card>
            )}
          </div>
        )}
      </main>
    </div>
  );
}


/** Minimal overview and a deeper insights view, both computed from what the portal already loaded. */
function IndustryInsights({ mode, industry, proposals, collaborations, problems, tags, setTab, t }) {
  const count = (rows, key) => rows.reduce((m, r) => { const k = r[key] || 'unknown'; m[k] = (m[k] || 0) + 1; return m; }, {});
  const stages = count(collaborations, 'stage');
  const categories = count(problems, 'ai_category');
  const proposalStatus = count(proposals, 'status');
  const matching = problems.filter((p) => tags.some((tg) => (p.ai_category || '').toLowerCase().includes(String(tg).toLowerCase().split(' ')[0])));
  const months = {};
  collaborations.forEach((c) => { if (c.created_at) { const m = String(c.created_at).slice(0, 7); months[m] = (months[m] || 0) + 1; } });
  const monthly = Object.entries(months).sort().map(([month, n]) => ({ month, count: n }));
  const entries = (o) => Object.entries(o).sort((a, b) => b[1] - a[1]);
  const maxOf = (o) => Math.max(1, ...Object.values(o));
  const active = collaborations.filter((c) => !['completed', 'closed', 'rejected'].includes(c.stage)).length;

  return (
    <div className="space-y-5">
      {!industry && <div className="rounded-3xl bg-white p-6 text-sm text-slate-600">{t('Create your industry profile in the Profile tab to start collaborating.')}</div>}
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Kpi label={t('Proposals open to you')} value={proposals.length} Icon={Lightbulb} tone="violet" />
        <Kpi label={t('Collaborations')} value={collaborations.length} sub={`${active} ${t('active')}`} Icon={Handshake} tone="green" />
        <Kpi label={t('Government posts')} value={problems.length} Icon={Briefcase} tone="orange" />
        <Kpi label={t('Match your domains')} value={matching.length} Icon={Target} tone="blue" />
      </div>

      {mode === 'overview' && (
        <div className="grid gap-5 xl:grid-cols-3">
          <div className="rounded-3xl p-6 text-white xl:col-span-1" style={{ backgroundColor: INK }}>
            <div className="text-xs font-bold uppercase tracking-wide text-slate-400">{t('Your focus')}</div>
            <div className="mt-2 flex flex-wrap gap-2">
              {tags.length ? tags.map((tg) => <span key={tg} className="rounded-full px-3 py-1 text-xs font-bold text-[#1D2333]" style={{ backgroundColor: LIME }}>{tg}</span>) : <span className="text-sm text-slate-300">{t('No domains selected yet.')}</span>}
            </div>
            <button type="button" onClick={() => setTab('profile')} className="mt-5 cursor-pointer text-xs font-bold text-slate-300 underline">{t('Edit domains')}</button>
          </div>
          <Panel title={t('Latest proposals')} className="xl:col-span-2" scroll={300}>
            <div className="space-y-2.5">
              {proposals.slice(0, 8).map((pr) => (
                <button key={pr.id} type="button" onClick={() => setTab('proposals')} className="flex w-full cursor-pointer items-center justify-between rounded-2xl bg-[#F6F6FB] px-4 py-3 text-left hover:bg-[#EDEDF7]">
                  <span className="truncate text-sm font-bold">{pr.title}</span>
                  <span className="ml-3 shrink-0 text-[11px] font-semibold text-slate-500">{pr.status}</span>
                </button>
              ))}
              {proposals.length === 0 && <Empty>{t('No proposals have been shared with industry yet.')}</Empty>}
            </div>
          </Panel>
        </div>
      )}

      {mode === 'insights' && (
        <div className="grid gap-5 xl:grid-cols-2">
          <Panel title={t('Collaborations over time')}>
            {monthly.length === 0 ? <Empty>{t('No collaborations yet.')}</Empty> : (
              <div className="h-64">
                <ResponsiveContainer>
                  <AreaChart data={monthly}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Area type="monotone" dataKey="count" stroke={INK} fill={LIME} fillOpacity={0.6} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </Panel>
          <Panel title={t('Collaboration stages')} scroll={300}>
            <div className="space-y-3">{entries(stages).map(([k, n], i) => <BarRow key={k} label={k.replace(/_/g, ' ')} value={n} max={maxOf(stages)} color={CHART[i % CHART.length]} />)}{collaborations.length === 0 && <Empty>{t('Nothing yet.')}</Empty>}</div>
          </Panel>
          <Panel title={t('Government posts by category')} scroll={320}>
            <div className="space-y-3">{entries(categories).map(([k, n], i) => <BarRow key={k} label={k === 'unknown' ? 'Uncategorised' : k} value={n} max={maxOf(categories)} color={CHART[i % CHART.length]} />)}{problems.length === 0 && <Empty>{t('Nothing yet.')}</Empty>}</div>
          </Panel>
          <Panel title={t('Proposals by status')} scroll={320}>
            <div className="space-y-3">{entries(proposalStatus).map(([k, n], i) => <BarRow key={k} label={k.replace(/_/g, ' ')} value={n} max={maxOf(proposalStatus)} color={CHART[(i + 3) % CHART.length]} />)}{proposals.length === 0 && <Empty>{t('Nothing yet.')}</Empty>}</div>
          </Panel>
        </div>
      )}
    </div>
  );
}
