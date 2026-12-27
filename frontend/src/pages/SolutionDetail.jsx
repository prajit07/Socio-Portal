import { useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { useParams, Link, useNavigate } from 'react-router-dom';
import { problemsApi, collaborationsApi, industriesApi } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { Button, Card, Badge, StatusBadge, Select, PageLoader, Alert } from '../components/ui';
import Navbar from '../components/Navbar';

export default function SolutionDetail() {
  const { t } = useTranslation();
  const roleLabels = {
    citizen: t('Citizen'), student: t('Student'), faculty: t('Faculty'),
    university_admin: t('University Admin'), industry: t('Industry'),
    government: t('Government'), admin: t('Admin'),
  };

  const INDUSTRY_ACTIONS = [
    {
      id: 'interested',
      label: t('Express Interest'),
      desc: t('Signal interest to start a conversation'),
      icon: '🤝',
      color: 'bg-blue-600 hover:bg-blue-700',
    },
    {
      id: 'funding',
      label: t('Fund Proposal'),
      desc: t('Commit funding to this solution'),
      icon: '💰',
      color: 'bg-emerald-600 hover:bg-emerald-700',
    },
    {
      id: 'prototype',
      label: t('Co-Develop'),
      desc: t('Join as a co-development partner'),
      icon: '🔬',
      color: 'bg-purple-600 hover:bg-purple-700',
    },
  ];

  const { problemId, solutionId } = useParams();
  const { user, loading: authLoading } = useAuth();
  const navigate = useNavigate();

  const [solution, setSolution] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [editing, setEditing] = useState(false);
  const [editData, setEditData] = useState({});

  // Industry-specific state
  const [industry, setIndustry] = useState(null);
  const [existingCollab, setExistingCollab] = useState(null);
  const [actionBusy, setActionBusy] = useState('');

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const r = await problemsApi.solutions.get(problemId, solutionId);
      setSolution(r.data);
      setEditData(r.data);

      // If industry user, load their profile and any existing collaboration
      if (user?.role === 'industry') {
        const indsRes = await industriesApi.mine().catch(() => ({ data: [] }));
        const myInd = (indsRes.data || [])[0] || null;
        setIndustry(myInd);
        if (myInd) {
          const collabRes = await collaborationsApi.list().catch(() => ({ data: [] }));
          const collabs = collabRes.data || [];
          const existing = collabs.find((c) => c.proposal_id === solutionId && c.industry_id === myInd.id);
          setExistingCollab(existing || null);
        }
      }
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to load solution.'));
    } finally {
      setLoading(false);
    }
  }, [problemId, solutionId, user]);

  // eslint-disable-next-line react/set-state-in-effect -- initial server data fetch
  useEffect(() => { if (!authLoading) fetchData(); }, [authLoading, fetchData]);

  // The text is final once accepted. A reviewer can still take the approval back.
  const locked = ['accepted', 'forwarded'].includes(solution?.status);

  const handleUpdate = async (e) => {
    e.preventDefault();
    try {
      const d = locked ? { status: editData.status } : {
        ...editData,
        tech_stack: typeof editData.tech_stack === 'string'
          ? editData.tech_stack.split(',').map((s) => s.trim()).filter(Boolean)
          : editData.tech_stack,
      };
      await problemsApi.solutions.update(problemId, solutionId, d);
      setEditing(false);
      fetchData();
    } catch (e) {
      alert(e.response?.data?.detail || t('Failed to update.'));
    }
  };

  const handleIndustryAction = async (stage) => {
    if (!industry) {
      setError(t('Please create your Industry profile first (Industry Dashboard → Profile tab).'));
      return;
    }
    setActionBusy(stage);
    setError('');
    try {
      const res = await collaborationsApi.create({
        proposal_id: solutionId,
        industry_id: industry.id,
        stage,
        notes: '',
      });
      const collabId = res.data?.id || res.data;
      navigate(`/industry/collaborations/${collabId}`);
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to start collaboration.'));
    } finally {
      setActionBusy('');
    }
  };

  const canEdit = user && (solution?.author_id === user.id || ['admin', 'university_admin', 'faculty'].includes(user.role));
  // Authors submit; somebody else reviews. The server enforces the same rule.
  const isReviewer = canEdit && solution?.author_id !== user.id && ['admin', 'university_admin', 'faculty'].includes(user.role);
  const canOpenEditor = canEdit && (!locked || (isReviewer && solution.status === 'accepted'));
  const statusOptions = [
    { value: 'draft', label: t('Draft') },
    { value: 'submitted', label: t('Submitted') },
    { value: 'under_review', label: t('Under Review') },
    { value: 'accepted', label: t('Accepted') },
    { value: 'rejected', label: t('Rejected') },
    { value: 'forwarded', label: t('Forwarded') },
  ].filter((o) => o.value === solution?.status || (
    isReviewer ? !['draft', 'forwarded'].includes(o.value) : ['draft', 'submitted'].includes(o.value)
  ));

  if (authLoading || loading) return <PageLoader />;
  if (error && !solution) return (
    <div className="min-h-screen bg-bg-soft">
      <Navbar />
      <main className="max-w-3xl mx-auto px-4 py-12 text-center">
        <Card className="py-12">
          <h2 className="text-xl font-semibold text-primary-navy">{t('Solution Not Found')}</h2>
          <p className="text-ink-soft mt-2">{error}</p>
          <Link to={`/problems/${problemId}`} className="mt-4 inline-block">
            <Button>{t('Back to Problem')}</Button>
          </Link>
        </Card>
      </main>
    </div>
  );

  return (
    <div className="min-h-screen bg-bg-soft">
      <Navbar />
      <main className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <Link to={`/problems/${problemId}`} className="inline-flex items-center gap-1 text-sm text-primary hover:underline mb-6">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
          </svg>
          {t('Back to Problem')}
        </Link>

        {error && <Alert variant="danger" className="mb-4">{error}</Alert>}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Main card */}
          <div className="lg:col-span-2">
            <Card className="overflow-hidden">
              <div className="h-1 bg-gradient-to-r from-emerald-500 to-teal-500" />
              <div className="p-6 border-b border-line flex justify-between items-start">
                <div>
                  <h1 className="text-2xl font-bold text-primary-navy">{solution.title}</h1>
                  <div className="flex gap-2 mt-2 flex-wrap">
                    <StatusBadge status={solution.status} />
                    <Badge variant="outline">{roleLabels[solution.author?.role] || t('Unknown')}</Badge>
                  </div>
                </div>
                {canOpenEditor && !editing && <Button onClick={() => setEditing(true)}>{t('Edit')}</Button>}
              </div>

              <div className="p-6">
                {editing ? (
                  <form onSubmit={handleUpdate} className="space-y-4">
                    {locked && <Alert variant="info">{t('This proposal was accepted and can no longer be edited.')}</Alert>}
                    <fieldset disabled={locked} className="space-y-4">
                    <div>
                      <label className="block text-sm font-semibold text-ink mb-1">{t('Title *')}</label>
                      <input value={editData.title} onChange={(e) => setEditData({ ...editData, title: e.target.value })} required className="w-full px-4 py-2.5 rounded-lg border border-line focus:border-primary focus:ring-2 focus:ring-primary/20 text-sm" />
                    </div>
                    <div>
                      <label className="block text-sm font-semibold text-ink mb-1">{t('Description *')}</label>
                      <textarea value={editData.description} onChange={(e) => setEditData({ ...editData, description: e.target.value })} required rows={4} className="w-full px-4 py-2.5 rounded-lg border border-line focus:border-primary focus:ring-2 focus:ring-primary/20 text-sm" />
                    </div>
                    <div>
                      <label className="block text-sm font-semibold text-ink mb-1">{t('Approach')}</label>
                      <textarea value={editData.approach || ''} onChange={(e) => setEditData({ ...editData, approach: e.target.value })} rows={3} className="w-full px-4 py-2.5 rounded-lg border border-line focus:border-primary focus:ring-2 focus:ring-primary/20 text-sm" />
                    </div>
                    <div>
                      <div>
                        <label className="block text-sm font-semibold text-ink mb-1">{t('Tech Stack')}</label>
                        <input value={Array.isArray(editData.tech_stack) ? editData.tech_stack.join(', ') : editData.tech_stack || ''} onChange={(e) => setEditData({ ...editData, tech_stack: e.target.value })} className="w-full px-4 py-2.5 rounded-lg border border-line focus:border-primary focus:ring-2 focus:ring-primary/20 text-sm" placeholder={t('React, Python, FastAPI')} />
                      </div>
                    </div>
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="block text-sm font-semibold text-ink mb-1">{t('Timeline')}</label>
                        <input value={editData.estimated_timeline || ''} onChange={(e) => setEditData({ ...editData, estimated_timeline: e.target.value })} className="w-full px-4 py-2.5 rounded-lg border border-line focus:border-primary focus:ring-2 focus:ring-primary/20 text-sm" placeholder={t('3 months')} />
                      </div>
                      <div>
                        <label className="block text-sm font-semibold text-ink mb-1">{t('Budget')}</label>
                        <input value={editData.estimated_budget || ''} onChange={(e) => setEditData({ ...editData, estimated_budget: e.target.value })} className="w-full px-4 py-2.5 rounded-lg border border-line focus:border-primary focus:ring-2 focus:ring-primary/20 text-sm" placeholder={t('₹5,00,000')} />
                      </div>
                    </div>
                    <div>
                      <label className="block text-sm font-semibold text-ink mb-1">{t('GitHub URL')}</label>
                      <input value={editData.github_url || ''} onChange={(e) => setEditData({ ...editData, github_url: e.target.value })} className="w-full px-4 py-2.5 rounded-lg border border-line focus:border-primary focus:ring-2 focus:ring-primary/20 text-sm" placeholder={t('https://github.com/...')} />
                    </div>
                    <div>
                      <label className="block text-sm font-semibold text-ink mb-1">{t('Demo URL')}</label>
                      <input value={editData.demo_url || ''} onChange={(e) => setEditData({ ...editData, demo_url: e.target.value })} className="w-full px-4 py-2.5 rounded-lg border border-line focus:border-primary focus:ring-2 focus:ring-primary/20 text-sm" placeholder={t('https://...')} />
                    </div>
                    </fieldset>
                    <Select label={t('Status')} value={editData.status} onChange={(e) => setEditData({ ...editData, status: e.target.value })} options={statusOptions} />
                    <div className="flex justify-end gap-3">
                      <Button variant="secondary" type="button" onClick={() => setEditing(false)}>{t('Cancel')}</Button>
                      <Button type="submit">{t('Save Changes')}</Button>
                    </div>
                  </form>
                ) : (
                  <div className="space-y-6">
                    <div>
                      <h3 className="font-semibold text-primary-navy mb-2">{t('Description')}</h3>
                      <p className="text-ink-soft whitespace-pre-wrap text-sm leading-relaxed">{solution.description}</p>
                    </div>
                    {solution.approach && (
                      <div>
                        <h3 className="font-semibold text-primary-navy mb-2">{t('Approach')}</h3>
                        <p className="text-ink-soft whitespace-pre-wrap text-sm leading-relaxed">{solution.approach}</p>
                      </div>
                    )}
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm border-t border-line pt-4">
                      {solution.tech_stack?.length > 0 && (
                        <div className="col-span-2">
                          <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted mb-1">{t('Tech Stack')}</p>
                          <div className="flex flex-wrap gap-1 mt-1">
                            {solution.tech_stack.map((t) => <Badge key={t} variant="outline" size="sm">{t}</Badge>)}
                          </div>
                        </div>
                      )}
                      {solution.estimated_timeline && (
                        <div>
                          <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted mb-1">{t('Timeline')}</p>
                          <p className="font-medium text-primary-navy">{solution.estimated_timeline}</p>
                        </div>
                      )}
                      {solution.estimated_budget && (
                        <div>
                          <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted mb-1">{t('Budget')}</p>
                          <p className="font-medium text-primary-navy">{solution.estimated_budget}</p>
                        </div>
                      )}
                    </div>
                    <div className="flex gap-2 flex-wrap">
                      {solution.github_url && (
                        <a href={solution.github_url} target="_blank" rel="noopener noreferrer">
                          <Button variant="secondary" size="sm">{t('🐙 GitHub')}</Button>
                        </a>
                      )}
                      {solution.demo_url && (
                        <a href={solution.demo_url} target="_blank" rel="noopener noreferrer">
                          <Button size="sm">{t('🚀 Live Demo')}</Button>
                        </a>
                      )}
                    </div>
                  </div>
                )}
              </div>
            </Card>
          </div>

          {/* Sidebar — Industry actions */}
          <div className="space-y-4">
            {user?.role === 'industry' && (
              <Card>
                <h3 className="font-bold text-primary-navy mb-1">{t('Industry Actions')}</h3>
                <p className="text-xs text-ink-soft mb-4">{t('Partner with this university team to bring this solution to life.')}</p>

                {existingCollab ? (
                  <div className="space-y-3">
                    <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-3 text-sm text-emerald-700 font-semibold text-center">
                      {t('✅ Active Collaboration')}
                    </div>
                    <p className="text-xs text-ink-muted text-center">{t('Stage:')} <span className="font-semibold capitalize">{existingCollab.stage.replace('_', ' ')}</span></p>
                    <Link to={`/industry/collaborations/${existingCollab.id}`} className="block">
                      <Button className="w-full">{t('Open Workspace →')}</Button>
                    </Link>
                  </div>
                ) : (
                  <div className="space-y-3">
                    {INDUSTRY_ACTIONS.map((action) => (
                      <button
                        key={action.id}
                        onClick={() => handleIndustryAction(action.id)}
                        disabled={!!actionBusy}
                        className={`w-full flex items-center gap-3 px-4 py-3 rounded-lg text-white text-sm font-semibold transition ${action.color} disabled:opacity-60`}
                      >
                        <span className="text-xl">{action.icon}</span>
                        <div className="text-left">
                          <div>{actionBusy === action.id ? t('Processing…') : action.label}</div>
                          <div className="text-xs font-normal opacity-80">{action.desc}</div>
                        </div>
                      </button>
                    ))}
                    {!industry && (
                      <p className="text-xs text-ink-muted text-center mt-2">
                        {t('You need an industry profile to collaborate.')}{' '}
                        <Link to="/industry/dashboard" className="text-primary underline">{t('Create one →')}</Link>
                      </p>
                    )}
                  </div>
                )}
              </Card>
            )}

            {/* Metadata card */}
            <Card>
              <h3 className="font-bold text-primary-navy mb-3">{t('Details')}</h3>
              <dl className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <dt className="text-ink-muted">{t('Solution ID')}</dt>
                  <dd className="font-mono text-xs text-ink-soft">{solution.id}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-ink-muted">{t('Submitted')}</dt>
                  <dd className="text-ink-soft">{new Date(solution.created_at).toLocaleDateString()}</dd>
                </div>
                <div className="flex justify-between items-center">
                  <dt className="text-ink-muted">{t('Status')}</dt>
                  <dd><StatusBadge status={solution.status} size="sm" /></dd>
                </div>
              </dl>
            </Card>
          </div>
        </div>
      </main>
    </div>
  );
}