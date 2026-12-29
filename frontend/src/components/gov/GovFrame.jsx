import { useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import GovShell from './GovShell';
import ChangePasswordGate from '../ChangePasswordGate';

const TITLES = [
  ['/problems/map', 'Problem Map'], ['/map', 'Problem Map'], ['/problems', 'Problems'], ['/notifications', 'Notifications'],
  ['/settings', 'Settings'], ['/profile', 'Profile'], ['/gov/post-problem', 'Post a problem'],
  ['/citizen/dashboard', 'Dashboard'], ['/citizen/submit-problem', 'Report a problem'],
  ['/insights', 'Platform insights'], ['/review/colleges', 'College reviews'], ['/university/faculty', 'Faculty'], ['/university/students', 'Students'], ['/university/teams/new', 'Form a team'], ['/university/teams', 'Team'], ['/university/proposals', 'Proposal'], ['/university', 'Workspace'],
  ['/industry/collaborations', 'Collaboration'], ['/industry', 'Industry portal'],
];

/** Gives every signed-in role the same dashboard frame (sidebar, top bar, scrolling page area). */
export default function GovFrame({ children }) {
  const { user } = useAuth();
  const { pathname } = useLocation();
  if (!user) return children;
  const title = (TITLES.find(([p]) => pathname === p || pathname.startsWith(p + '/') || (p === '/problems' && pathname.startsWith('/problems/'))) || [null, 'Socio Connect'])[1];
  // The page keeps its own top bar in the markup; the shell hides it (see index.css).
  return <GovShell title={title}><div className="gov-embedded">{children}</div><ChangePasswordGate /></GovShell>;
}
