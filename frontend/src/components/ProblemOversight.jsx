import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { problemsApi } from '../api/client';
import { AUDIENCES, ROUTES, problemStatusKey } from '../lib/problemStatus';
import { Alert, Button, Card, Select } from './ui';

const ACTION_LABELS = { open: 'Reopen', closed: 'Close problem' };
const GOVERNMENT_ONLY_ACTIONS = { open: 'Move back to open', in_review: 'Start processing', implemented: 'Mark as completed' };

/** Route and status controls for government and admins. */
export default function ProblemOversight({ problem, onChanged }) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const byGovernment = problem.source === 'government';
  const governmentOnly = problem.route === 'government_only';

  const run = async (request) => {
    setBusy(true);
    setError('');
    try {
      await request();
      await onChanged();
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to update the problem.'));
    } finally {
      setBusy(false);
    }
  };

  const actionLabel = (status) => {
    if (governmentOnly && problem.status === 'implemented' && status === 'in_review') return t('Move back to processing');
    return t((governmentOnly && GOVERNMENT_ONLY_ACTIONS[status]) || ACTION_LABELS[status] || problemStatusKey(status, problem.route));
  };

  const choices = byGovernment ? AUDIENCES : ROUTES;
  const current = byGovernment ? problem.audience : problem.route;
  const options = choices.map((o) => ({ value: o.value, label: t(o.label) }));
  if (!current) options.unshift({ value: '', label: t('Not routed yet') });

  return (
    <Card>
      <h3 className="font-bold text-primary-navy mb-3">{t('Manage problem')}</h3>
      {error && <Alert variant="danger" className="mb-3">{error}</Alert>}
      <Select
        label={t('Who can see this problem')}
        name="route"
        value={current || ''}
        disabled={busy}
        onChange={(e) => e.target.value && run(() => problemsApi.setRoute(
          problem.id,
          byGovernment ? { audience: e.target.value } : { route: e.target.value }
        ))}
        options={options}
      />
      {!byGovernment && problem.route_set_by && (
        <p className="mt-2 text-xs text-ink-muted">
          {problem.route_set_by === 'manual' ? t('Chosen by a person') : t('Chosen by AI')}
          {problem.route_confidence != null && ` · ${t('AI confidence: {{value}}%', { value: Math.round(problem.route_confidence * 100) })}`}
        </p>
      )}
      {problem.allowed_statuses?.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-2">
          {problem.allowed_statuses.map((status, i) => (
            <Button
              key={status}
              size="sm"
              variant={i === 0 ? 'primary' : 'secondary'}
              disabled={busy}
              onClick={() => run(() => problemsApi.update(problem.id, { status }))}
            >
              {actionLabel(status)}
            </Button>
          ))}
        </div>
      )}
    </Card>
  );
}
