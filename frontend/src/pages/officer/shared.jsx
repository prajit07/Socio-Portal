import { Pill } from '../../components/gov/ui';

export const STATUS_LABEL = {
  ASSIGNED: 'Assigned', ACCEPTED: 'Accepted', IN_PROGRESS: 'In progress', REASSIGNED: 'Reassigned',
  ESCALATED: 'Escalated', RESOLVED: 'Resolved', CLOSED: 'Closed',
  PENDING_DEPARTMENT_REVIEW: 'Needs department review', PENDING_LOCATION: 'Needs location',
  PENDING_OFFICE_MAPPING: 'Needs office mapping', PENDING_OFFICER_MAPPING: 'Needs officer',
};
const STATUS_TONE = {
  ASSIGNED: 'blue', ACCEPTED: 'violet', IN_PROGRESS: 'yellow', REASSIGNED: 'orange', ESCALATED: 'rose',
  RESOLVED: 'green', CLOSED: 'green',
};
const PRIORITY_TONE = { critical: 'rose', high: 'orange', medium: 'yellow', low: 'green' };

// Tabs on the grievance list. `status` is sent to the API as a comma list.
export const LIST_TABS = [
  { key: 'all', label: 'All', status: '' },
  { key: 'action', label: 'Needs action', status: 'ASSIGNED,REASSIGNED,ESCALATED' },
  { key: 'progress', label: 'In progress', status: 'ACCEPTED,IN_PROGRESS' },
  { key: 'done', label: 'Resolved', status: 'RESOLVED,CLOSED' },
];

export const GrievanceStatus = ({ status }) => <Pill tone={STATUS_TONE[status] || 'violet'}>{STATUS_LABEL[status] || status}</Pill>;
export const PriorityTag = ({ priority }) => (priority ? <Pill tone={PRIORITY_TONE[priority] || 'violet'}>{priority}</Pill> : null);

export const fmt = (d) => (d ? new Date(d).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '-');

export function errorText(err, fallback = 'Something went wrong') {
  const d = err?.response?.data?.detail;
  return typeof d === 'string' ? d : fallback;
}

/** One complaint row used by the dashboard and the list. */
export function GrievanceRow({ g, Link }) {
  return (
    <Link to={`/officer/grievances/${g.id}`} className="flex items-center justify-between gap-4 rounded-2xl bg-[#F6F6FB] px-4 py-3 transition hover:bg-[#EDEDF7]">
      <div className="min-w-0">
        <div className="truncate text-sm font-extrabold">{g.title}</div>
        <div className="truncate text-xs text-slate-500">{g.office?.name} · {g.address || g.id}</div>
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1.5 sm:flex-row sm:items-center">
        {g.overdue && <span className="text-[11px] font-extrabold text-rose-500">OVERDUE</span>}
        <PriorityTag priority={g.priority} />
        <GrievanceStatus status={g.status} />
      </div>
    </Link>
  );
}
