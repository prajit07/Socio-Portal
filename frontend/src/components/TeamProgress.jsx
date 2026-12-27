import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { Card, StatusBadge } from './ui';

/**
 * How many teams work on a problem, plus the teams this user may see.
 * `progress` comes from GET /problems/:id/progress, which hides the rest.
 */
export default function TeamProgress({ problemId, progress, role }) {
  const { t } = useTranslation();
  if (!progress) return null;
  const { team_count: count, teams } = progress;
  const title = ['government', 'admin', 'citizen'].includes(role) ? t('Team progress') : t('Your progress');

  return (
    <Card>
      <h2 className="font-bold text-primary-navy">{title}</h2>
      <p className="mt-1 text-sm text-ink-soft">{t('Teams working on this problem: {{n}}', { n: count })}</p>
      {teams.length > 0 && (
        <ul className="mt-3 space-y-2">
          {teams.map((team, i) => (
            <li key={team.team_id || i} className="flex items-center justify-between gap-3 border border-line rounded-card p-3">
              <div className="min-w-0">
                <p className="text-sm font-semibold text-primary-navy truncate">
                  {team.name || t('Team {{n}}', { n: i + 1 })}
                </p>
                {team.institute && <p className="text-xs text-ink-muted truncate">{team.institute}</p>}
                {team.proposal_id && (
                  <Link to={`/problems/${problemId}/solutions/${team.proposal_id}`} className="text-xs text-primary hover:underline">
                    {team.proposal_title}
                  </Link>
                )}
              </div>
              <StatusBadge status={team.stage} size="sm" />
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
