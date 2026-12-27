import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { problemsApi } from '../api/client';
import { ROUTES } from '../lib/problemStatus';
import { Alert, Card, Select } from './ui';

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
    <Card className="mt-6">
      <h2 className="font-bold text-primary-navy">{t('Route review')} ({problems.length})</h2>
      <p className="text-sm text-ink-soft mt-1 mb-4">
        {t('The AI was not sure about these problems. Choose who should work on them.')}
      </p>
      {error && <Alert variant="danger" className="mb-3">{error}</Alert>}
      <div className="space-y-3 max-h-96 overflow-y-auto">
        {problems.map((p) => (
          <div key={p.id} className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-line pb-3 last:border-0">
            <div className="min-w-0">
              <Link to={`/problems/${p.id}`} className="font-semibold text-primary-navy hover:underline">{p.title}</Link>
              <p className="text-xs text-ink-muted line-clamp-2">{p.description}</p>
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
    </Card>
  );
}
