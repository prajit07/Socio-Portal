import { useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { useParams, Link, useNavigate } from 'react-router-dom';
import Navbar from '../components/Navbar';
import { useAuth } from '../context/AuthContext';
import { problemsApi, aiApi, fileUrl } from '../api/client';
import ProblemDeleteButton from '../components/ProblemDeleteButton';
import ProblemOversight from '../components/ProblemOversight';
import TeamProgress from '../components/TeamProgress';
import { acceptsTeams } from '../lib/problemStatus';
import { Button, Card, StatusBadge, PriorityBadge, Badge, Alert, PageLoader } from '../components/ui';
import PhotoPopup from '../components/PhotoPopup';
import ResolvedFeedback from '../components/ResolvedFeedback';

const ORDER = ['pending_validation', 'validated', 'open', 'in_review', 'proposal_submitted', 'in_collaboration', 'prototype', 'pilot', 'implemented', 'closed'];

// Statuses that only problems from before per-team progress can still have.
const OLD_STAGES = ['validated', 'in_review', 'proposal_submitted', 'in_collaboration', 'prototype', 'pilot', 'implemented'];

function Timeline({ status, route }) {
  const { t } = useTranslation();
  const START = [
    { key: 'pending_validation', label: t('Submitted') },
    { key: 'open', label: t('Open & Routed') },
  ];
  const GOVERNMENT_ONLY = [
    ...START,
    { key: 'in_review', label: t('Processing') },
    { key: 'implemented', label: t('Completed') },
  ];
  const OLD_TIMELINE = [
    { key: 'pending_validation', label: t('Submitted') },
    { key: 'validated', label: t('Validated') },
    { key: 'open', label: t('Open & Routed') },
    { key: 'in_review', label: t('In Review') },
    { key: 'proposal_submitted', label: t('Proposal Submitted') },
    { key: 'in_collaboration', label: t('In Collaboration') },
    { key: 'prototype', label: t('Prototype') },
    { key: 'pilot', label: t('Pilot') },
    { key: 'implemented', label: t('Implemented') },
  ];
  let timeline = [...START, { key: 'closed', label: t('Closed') }];
  if (route === 'government_only') timeline = GOVERNMENT_ONLY;
  else if (OLD_STAGES.includes(status)) timeline = OLD_TIMELINE;
  const idx = ORDER.indexOf(status);
  return (
    <ol className="relative border-l border-line ml-3 space-y-4">
      {timeline.map((step) => {
        const reached = idx >= ORDER.indexOf(step.key);
        return (
          <li key={step.key} className="ml-4">
            <span className={`absolute -left-[9px] flex h-4 w-4 items-center justify-center rounded-full ${reached ? 'bg-primary' : 'bg-line'}`} />
            <p className={`text-sm font-semibold ${reached ? 'text-primary-navy' : 'text-ink-muted'}`}>{step.label}</p>
          </li>
        );
      })}
    </ol>
  );
}

export default function ProblemTrack() {
  const { t } = useTranslation();
  const { id } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [problem, setProblem] = useState(null);
  const [evidence, setEvidence] = useState([]);
  const [solutions, setSolutions] = useState([]);
  const [progress, setProgress] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [analyzing, setAnalyzing] = useState(false);
  
  const [targetLang, setTargetLang] = useState('English');
  const [translating, setTranslating] = useState(false);
  const [translatedProblem, setTranslatedProblem] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [p, ev, sol, prog] = await Promise.all([
        problemsApi.get(id),
        problemsApi.listEvidence(id).catch(() => ({ data: [] })),
        problemsApi.solutions.list(id).catch(() => ({ data: [] })),
        problemsApi.progress(id).catch(() => ({ data: null })),
      ]);
      setProblem(p.data);
      setEvidence(ev.data || []);
      setSolutions(sol.data || []);
      setProgress(prog.data);
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to load problem.'));
    } finally {
      setLoading(false);
    }
  }, [id]);

  // eslint-disable-next-line react/set-state-in-effect -- initial server data fetch
  useEffect(() => { load(); }, [load]);

  const runAnalysis = async () => {
    setAnalyzing(true);
    try {
      await aiApi.analyze(id);
      await load();
    } catch (e) {
      setError(e.response?.data?.detail || t('Analysis failed.'));
    } finally {
      setAnalyzing(false);
    }
  };

  if (loading) return <PageLoader />;
  if (error && !problem) return (
    <div className="min-h-screen bg-bg-soft"><Navbar /><main className="mx-auto max-w-3xl px-4 py-12"><Alert variant="danger">{error}</Alert><Link to="/problems" className="mt-4 inline-block"><Button>{t('Back to Problems')}</Button></Link></main></div>
  );
  if (!problem) return null;

  const isOwner = problem.submitter_id === user?.id;
  const canOversee = user?.role === 'government';
  const canFormTeam = ['student', 'faculty', 'university_admin'].includes(user?.role) && acceptsTeams(problem);
  const showTeams = problem.route !== 'government_only' || progress?.team_count > 0;

  const handleTranslate = async () => {
    if (targetLang === 'English') {
      setTranslatedProblem(null);
      return;
    }
    setTranslating(true);
    setError('');
    try {
      const [titleRes, descRes] = await Promise.all([
        aiApi.translate(problem.title, targetLang),
        aiApi.translate(problem.description, targetLang)
      ]);
      setTranslatedProblem({
        ...problem,
        title: titleRes.data.translated_text,
        description: descRes.data.translated_text,
      });
    } catch {
      setError(t('Translation failed.'));
    } finally {
      setTranslating(false);
    }
  };

  const displayProblem = translatedProblem || problem;
  const languages = ['English', 'Hindi', 'Tamil', 'Telugu', 'Malayalam', 'Kannada', 'Marathi', 'Bengali'];

  return (
    <div className="min-h-screen bg-bg-soft">
      <Navbar />
      <main className="mx-auto max-w-[1100px] px-4 sm:px-6 lg:px-8 py-8">
        <Link to="/problems" className="inline-flex items-center gap-1 text-sm text-primary hover:underline mb-6">
          <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" /></svg>
          {t('Back to Problems')}
        </Link>

        {error && <Alert variant="danger" className="mb-6">{error}</Alert>}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-6">
            <Card>
              <div className="flex flex-wrap items-start justify-between gap-4 mb-3">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={displayProblem.status} route={problem.route} />
                  {problem.source === 'government' && <Badge color="warning">{t('Government post')}</Badge>}
                  {displayProblem.ai_priority && <PriorityBadge priority={displayProblem.ai_priority} />}
                  {displayProblem.ai_category && <Badge color="primary">{t(displayProblem.ai_category)}</Badge>}
                </div>
                <div className="flex items-center gap-2">
                  <select 
                    value={targetLang} 
                    onChange={(e) => setTargetLang(e.target.value)}
                    className="text-xs border border-line rounded px-2 py-1 bg-bg-soft"
                  >
                    {languages.map(l => <option key={l} value={l}>{l}</option>)}
                  </select>
                  <Button type="button" size="sm" variant="secondary" onClick={handleTranslate} loading={translating} disabled={translating}>
                    {t('Translate')}
                  </Button>
                </div>
              </div>
              <h1 className="text-2xl font-extrabold text-primary-navy">{displayProblem.title}</h1>
              <p className="mt-3 text-ink-soft whitespace-pre-wrap">{displayProblem.description}</p>

              {problem.address && (
                <div className="mt-4 flex items-start gap-2 text-sm text-ink-soft bg-bg-soft rounded-card p-3">
                  <svg className="h-5 w-5 text-primary mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17.657 16.657L13.414 20.9a2 2 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" /><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 11a3 3 0 11-6 0 3 3 0 016 0z" /></svg>
                  <div><div className="font-semibold text-primary-navy">{t('Location')}</div>{problem.address}{problem.latitude && <div className="text-xs text-ink-muted">{problem.latitude}, {problem.longitude}</div>}</div>
                </div>
              )}

              {problem.ai_tags?.length > 0 && (
                <div className="mt-4">
                  <div className="text-xs font-semibold uppercase tracking-wide text-ink-muted mb-2">{t('AI Tags')}</div>
                  <div className="flex flex-wrap gap-2">
                    {problem.ai_tags.map((t) => <Badge key={t} variant="outline">{t}</Badge>)}
                  </div>
                </div>
              )}

              {problem.submitter_id === user?.id && <ResolvedFeedback problemId={id} onChanged={load} />}

              {problem.status === 'duplicate' && !problem.ai_duplicate_of && (
                <Alert variant="warning" className="mt-4">{t('This problem looks like one that was already reported.')}</Alert>
              )}

              {problem.ai_duplicate_of && (
                <Alert variant="warning" className="mt-4">
                  {t('This problem was flagged as a possible duplicate of')}{' '}
                  <Link to={`/problems/${problem.ai_duplicate_of}`} className="font-semibold underline">{problem.ai_duplicate_of}</Link>.
                </Alert>
              )}
            </Card>

            {/* Evidence */}
            <Card>
              <h2 className="font-bold text-primary-navy mb-3">{t('Evidence')} ({evidence.length})</h2>
              {evidence.length === 0 ? (
                <p className="text-sm text-ink-muted">{t('No evidence uploaded yet.')}</p>
              ) : (
                <ul className="space-y-2">
                  {evidence.map((e) => (
                    <li key={e.id} className="flex items-center justify-between border border-line rounded-card p-3">
                      <div className="flex items-center gap-3">
                        <Badge color="navy">{e.type}</Badge>
                        {e.type === 'image' && e.file_url
                          ? <PhotoPopup src={fileUrl(e.file_url)} alt={t('Evidence')} />
                          : e.file_url
                            ? <a href={fileUrl(e.file_url)} target="_blank" rel="noreferrer" className="text-sm text-primary hover:underline">{e.file_url.split('/').pop()}</a>
                            : <span className="text-sm text-ink-muted">{t('Photo removed after the problem was resolved')}</span>}
                      </div>
                      {e.type === 'audio' && e.file_url && (
                        <audio controls src={fileUrl(e.file_url)} className="h-8" />
                      )}
                    </li>
                  ))}
                </ul>
              )}
              {evidence.find((e) => e.transcript) && (
                <div className="mt-3">
                  <div className="text-xs font-semibold uppercase tracking-wide text-ink-muted mb-1">{t('Transcripts')}</div>
                  {evidence.filter((e) => e.transcript).map((e) => (
                    <p key={e.id} className="text-sm text-ink-soft bg-bg-soft rounded-card p-3 mb-2">{e.transcript}</p>
                  ))}
                </div>
              )}
            </Card>

            {showTeams && <TeamProgress problemId={id} progress={progress} role={user?.role} />}

            {/* Solutions / Proposals preview. Citizens see progress, not proposals. */}
            {showTeams && user?.role !== 'citizen' && <Card>
              <h2 className="font-bold text-primary-navy mb-3">{t('Proposals')} ({solutions.length})</h2>
              {solutions.length === 0 ? (
                <p className="text-sm text-ink-muted">{t('No proposals to show.')}</p>
              ) : (
                <ul className="space-y-3">
                  {solutions.map((s) => (
                    <li key={s.id}>
                      <Link to={`/problems/${id}/solutions/${s.id}`} className="block border border-line rounded-card p-3 hover:border-primary hover:bg-primary/5 transition">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-primary-navy">{s.title}</span>
                          <StatusBadge status={s.status} size="sm" />
                        </div>
                        <p className="text-sm text-ink-soft mt-1 line-clamp-2">{s.description}</p>
                        <p className="text-xs text-primary mt-2 font-semibold">{t('View details →')}</p>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>}
          </div>

          {/* Sidebar */}
          <div className="space-y-6">
            {canOversee && <ProblemOversight problem={problem} onChanged={load} />}
            {canFormTeam && (
              <Card>
                <h3 className="font-bold text-primary-navy mb-2">{t('Work on this problem')}</h3>
                <p className="text-sm text-ink-soft mb-3">{t('Several teams can work on the same problem, each with its own solution.')}</p>
                <Link to={`/university/teams/new?problemId=${problem.id}`}>
                  <Button size="sm" className="w-full">{t('Form a Team')}</Button>
                </Link>
              </Card>
            )}
            <Card>
              <h3 className="font-bold text-primary-navy mb-3">{t('Progress')}</h3>
              <Timeline status={problem.status} route={problem.route} />
              {isOwner && (
                <Button variant="secondary" size="sm" className="mt-4 w-full" onClick={runAnalysis} loading={analyzing}>
                  {t('Re-run AI Analysis')}
                </Button>
              )}
            </Card>
            <Card>
              <h3 className="font-bold text-primary-navy mb-2">{t('Submitted')}</h3>
              <p className="text-sm text-ink-soft">{new Date(problem.created_at).toLocaleString()}</p>
              <p className="text-xs text-ink-muted mt-1 font-mono">{problem.id}</p>
              {isOwner && (
                <div className="mt-3">
                  <ProblemDeleteButton
                    problemId={problem.id}
                    canDelete={isOwner}
                    onDeleted={() => navigate('/problems')}
                  />
                </div>
              )}
            </Card>
          </div>
        </div>
      </main>
    </div>
  );
}
