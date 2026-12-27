import { useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { universitiesApi } from '../api/client';
import { Alert, Button, Card } from './ui';

// Lets an institute admin approve the faculty who signed up under the institute.
export default function FacultyApprovals({ universityId }) {
  const { t } = useTranslation();
  const [faculty, setFaculty] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      const { data } = await universitiesApi.members(universityId);
      setFaculty(data.filter((m) => m.role === 'faculty').sort((a, b) => a.is_approved - b.is_approved));
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to load faculty.'));
    }
  }, [universityId, t]);

  // eslint-disable-next-line react/set-state-in-effect -- initial server data fetch
  useEffect(() => { load(); }, [load]);

  const approve = async (userId) => {
    setBusyId(userId);
    setError('');
    try {
      await universitiesApi.approveFaculty(universityId, userId);
      await load();
    } catch (e) {
      setError(e.response?.data?.detail || t('Failed to approve this account.'));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <Card className="rounded-3xl">
      <h2 className="font-bold text-primary-navy mb-1">{t('Faculty')}</h2>
      <p className="text-xs text-ink-muted mb-3">{t('Approve only people you know. Faculty can review every proposal from your institute.')}</p>
      {error && <Alert variant="danger" className="mb-3">{error}</Alert>}
      <div className="space-y-3">
        {(faculty || []).map((m) => (
          <div key={m.id} className="flex items-center justify-between gap-3 border-b border-line pb-3">
            <div className="min-w-0">
              <p className="font-semibold text-primary-navy">{m.name}</p>
              <p className="text-xs text-ink-muted">
                {[m.email, m.department, m.is_email_verified ? t('verified') : t('unverified')].filter(Boolean).join(' · ')}
              </p>
            </div>
            {m.is_approved ? (
              <span className="text-xs text-tag-success font-semibold">{t('Approved')}</span>
            ) : (
              <Button size="sm" loading={busyId === m.user_id} onClick={() => approve(m.user_id)}>{t('Approve account')}</Button>
            )}
          </div>
        ))}
        {faculty?.length === 0 && <p className="text-ink-soft">{t('No faculty have joined yet.')}</p>}
      </div>
    </Card>
  );
}
