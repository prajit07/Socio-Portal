// Only government_only problems are "processed" and "completed" by government.
// They reuse the in_review and implemented statuses under clearer names; every
// other problem keeps the normal labels.
const GOVERNMENT_ONLY_LABELS = { in_review: 'Processing', implemented: 'Completed' };

/** Translation key for a problem's status. */
export function problemStatusKey(status, route) {
  const label = route === 'government_only' ? GOVERNMENT_ONLY_LABELS[status] : undefined;
  return label || (status || '').replace(/_/g, ' ');
}

export const ROUTES = [
  { value: 'innovation', label: 'Students and government' },
  { value: 'government_only', label: 'Government only' },
  { value: 'needs_review', label: 'Needs review' },
];

export const AUDIENCES = [
  { value: 'both', label: 'Students and industry' },
  { value: 'students', label: 'Students' },
  { value: 'industry', label: 'Industry' },
];

const CLOSED_TO_TEAMS = ['pending_validation', 'duplicate', 'rejected', 'implemented', 'closed'];

/** Whether new teams can start work on a problem the user can see. */
export const acceptsTeams = (problem) => !CLOSED_TO_TEAMS.includes(problem.status);
