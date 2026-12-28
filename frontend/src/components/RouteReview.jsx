import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { GitFork } from 'lucide-react';
import { problemsApi } from '../api/client';
import { ROUTES } from '../lib/problemStatus';
import { Alert, Select } from './ui';

/** Citizen problems the AI was not sure about. Government chooses who works on them. */
export default function RouteReview() {
  const { t } = useTranslation();
  const [problems, setProblems] = useState([]);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      const { data } = await problemsApi.list({ needs_route: true, limit: 100 });
      setProblems(data);
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to load problems.'));
    }
  }, [t]);

  // eslint-disable-next-line react/set-state-in-effect -- initial server data fetch
  useEffect(() => { load(); }, [load]);

  const choose = async (id, route) => {
    setBusyId(id);
    setError('');
    try {
      await problemsApi.setRoute(id, { route });
      await load();
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to update the problem.'));
    } finally {
      setBusyId(null);
    }
  };

  if (problems.length === 0 && !error) return null;

  const options = [
    { value: '', label: t('Not routed yet') },
    ...ROUTES.filter((r) => r.value !== 'needs_review').map((r) => ({ value: r.value, label: t(r.label) })),
  ];

  return (
    <div className="rounded-3xl bg-white border border-orange-200/80 shadow-[0_2px_12px_rgba(249,115,22,0.06)] p-5 sm:p-6 my-6">
      <div className="flex items-center justify-between gap-3 mb-2">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-xl bg-orange-50 text-[#EA580C] flex items-center justify-center">
            <GitFork className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-[15px] font-bold text-slate-900">
              {t('Route review')}
              <span className="ml-2 rounded-full bg-orange-100 text-[#EA580C] px-2.5 py-0.5 text-xs font-bold">
                {problems.length}
              </span>
            </h2>
            <p className="text-xs text-slate-500">
              {t('The AI was not sure about these problems. Choose who should work on them.')}
            </p>
          </div>
        </div>
      </div>

      {error && <Alert variant="danger" className="my-3">{error}</Alert>}

      <div className="space-y-2.5 mt-4 max-h-96 overflow-y-auto">
        {problems.map((p) => (
          <div
            key={p.id}
            className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-2xl bg-slate-50/80 border border-slate-100 p-3.5"
          >
            <div className="min-w-0">
              <Link to={`/problems/${p.id}`} className="text-sm font-bold text-slate-900 hover:text-[#EA580C] transition-colors">
                {p.title}
              </Link>
              <p className="text-xs text-slate-500 line-clamp-2 mt-0.5">{p.description}</p>
            </div>
            <div className="w-full sm:w-64 shrink-0">
              <Select
                aria-label={t('Who can see this problem')}
                name={`route-${p.id}`}
                value=""
                disabled={busyId === p.id}
                onChange={(e) => e.target.value && choose(p.id, e.target.value)}
                options={options}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
