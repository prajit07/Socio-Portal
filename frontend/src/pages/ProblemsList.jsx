import { useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import Navbar from '../components/Navbar';
import { useAuth } from '../context/AuthContext';
import { problemsApi } from '../api/client';
import { Input, Select, Card, StatusBadge, PriorityBadge, Alert, ListSkeleton } from '../components/ui';

export default function ProblemsList() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const [problems, setProblems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [filters, setFilters] = useState({ status: '', ai_category: '', ai_priority: '' });
  const STATUS_OPTIONS = [
    { value: '', label: t('All Statuses') },
    { value: 'open', label: t('Open') },
    { value: 'validated', label: t('Validated') },
    { value: 'in_review', label: t('In Review') },
    { value: 'proposal_submitted', label: t('Proposal Submitted') },
    { value: 'in_collaboration', label: t('In Collaboration') },
    { value: 'prototype', label: t('Prototype') },
    { value: 'pilot', label: t('Pilot') },
    { value: 'implemented', label: t('Implemented') },
    { value: 'closed', label: t('Closed') },
    { value: 'duplicate', label: t('Duplicate') },
  ];
  // Debounce text input: without this every keystroke fires GET /problems.
  const [debounced, setDebounced] = useState(filters);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(filters), 400);
    return () => clearTimeout(t);
  }, [filters]);

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const params = { limit: 50 };
      if (debounced.status) params.status = debounced.status;
      if (debounced.ai_category.trim()) params.ai_category = debounced.ai_category.trim();
      if (debounced.ai_priority) params.ai_priority = debounced.ai_priority;
      const res = await problemsApi.list(params);
      setProblems(res.data);
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to load problems.'));
    } finally {
      setLoading(false);
    }
  }, [debounced]);

  // eslint-disable-next-line react/set-state-in-effect -- refetch from server when filters change
  useEffect(() => { fetchData(); }, [fetchData]);
  useEffect(() => { document.title = t('Problems — Socio Connect'); }, []);

  // The API decides who sees what; this only explains it.
  const SUBTITLES = {
    citizen: t('Problems you reported.'),
    industry: t('Problems posted by government for industry.'),
    government: t('Citizen problems and government posts.'),
  };

  return (
    <div className="min-h-screen bg-bg-soft">
      <Navbar />
      <main className="mx-auto max-w-[1280px] px-4 sm:px-6 lg:px-8 py-8">
        <div className="gov-dup-title mb-6 flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
          <div>
            <h1 className="text-2xl font-extrabold text-primary-navy">
              {t('Problem Explorer')}
            </h1>
            <p className="text-ink-soft mt-1">
              {SUBTITLES[user?.role] || t('Innovation problems and government posts you can work on.')}
            </p>
          </div>
        </div>

        {error && <Alert variant="danger" className="mb-6">{error}</Alert>}

        <Card className="mb-6" padding="md">
          <div className="flex flex-col lg:flex-row lg:items-end gap-4">
            <Select
              label={t('Status')}
              options={STATUS_OPTIONS}
              value={filters.status}
              onChange={(e) => setFilters((f) => ({ ...f, status: e.target.value }))}
              className="lg:w-56"
            />
            <Input
              label={t('Category contains')}
              placeholder={t('e.g. Water, Health')}
              value={filters.ai_category}
              onChange={(e) => setFilters((f) => ({ ...f, ai_category: e.target.value }))}
              className="lg:flex-1"
            />
            <Select
              label={t('Priority')}
              options={[
                { value: '', label: t('Any priority') },
                { value: 'low', label: t('Low') },
                { value: 'medium', label: t('Medium') },
                { value: 'high', label: t('High') },
                { value: 'critical', label: t('Critical') },
              ]}
              value={filters.ai_priority}
              onChange={(e) => setFilters((f) => ({ ...f, ai_priority: e.target.value }))}
              className="lg:w-48"
            />
          </div>
        </Card>

        {loading ? (
          <ListSkeleton count={6} />
        ) : problems.length === 0 ? (
          <Card className="text-center py-12 text-slate-500">{t('No problems match your filters.')}</Card>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {problems.map((p) => (
              <Link key={p.id} to={`/problems/${p.id}`} className="group block h-full">
                <div className="h-full rounded-3xl bg-white border border-slate-100 p-5 shadow-[0_2px_12px_rgba(15,23,42,0.03)] hover:shadow-[0_12px_28px_rgba(43,98,246,0.09)] hover:border-blue-200/80 hover:-translate-y-0.5 transition-all duration-200 flex flex-col justify-between">
                  <div>
                    <div className="flex flex-col items-start gap-2 mb-3">
                      <StatusBadge status={p.status} route={p.route} size="sm" />
                      <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                        {p.ai_category && (
                          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide rounded-full bg-[#EFF5FF] text-[#2B62F6] px-2.5 py-1">
                            <span className="h-1.5 w-1.5 rounded-full bg-[#2B62F6]" />
                            {t(p.ai_category)}
                          </span>
                        )}
                        {p.source === 'government' && (
                          <span className="inline-flex items-center text-[11px] font-semibold uppercase tracking-wide rounded-full bg-orange-50 text-[#EA580C] px-2.5 py-1">
                            {t('Government post')}
                          </span>
                        )}
                      </div>
                    </div>
                    <h3 className="text-[15px] font-bold text-slate-900 group-hover:text-[#2B62F6] transition-colors line-clamp-2 leading-snug">
                      {p.title}
                    </h3>
                    <p className="text-xs leading-relaxed text-slate-500 mt-2 line-clamp-3">
                      {p.description}
                    </p>
                  </div>

                  <div className="mt-4 pt-3.5 border-t border-slate-100 flex items-center justify-between text-xs text-slate-400">
                    <span>
                      {new Date(p.created_at).toLocaleDateString()} · {t('Teams: {{n}}', { n: p.team_count })}
                    </span>
                    {p.ai_priority && <PriorityBadge priority={p.ai_priority} size="sm" />}
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
