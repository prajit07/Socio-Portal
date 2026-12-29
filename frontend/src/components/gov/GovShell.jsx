import { useEffect, useState } from 'react';
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard, ClipboardList, Building2, ListChecks, BarChart3, FileSpreadsheet, MapPinned, PlusCircle,
  Bell, Settings, LogOut, Menu, X, Landmark, Users, HardHat, GraduationCap, ShieldCheck, Cpu,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../../context/AuthContext';
import { useOfficer } from '../../lib/useOfficer';
import { LIME } from './theme';

const LANGS = [['en', 'English'], ['hi', 'हिंदी'], ['ta', 'தமிழ்'], ['te', 'తెలుగు'], ['ml', 'മലയാളം']];

const DISTRICT_NAV = [
  { to: '/gov/dashboard', label: 'Dashboard', Icon: LayoutDashboard },
  { to: '/problems', label: 'Problems', Icon: ListChecks },
  { to: '/gov/analytics', label: 'Analytics', Icon: BarChart3 },
  { to: '/gov/impact-reports', label: 'Impact Reports', Icon: FileSpreadsheet },
  { to: '/map', label: 'Problem Map', Icon: MapPinned },
  { to: '/gov/post-problem', label: 'Post Problem', Icon: PlusCircle },
  { to: '/insights', label: 'Platform insights', Icon: Cpu },
];
const OFFICER_NAV = [
  { to: '/officer/dashboard', label: 'My Office', Icon: Building2 },
  { to: '/officer/grievances', label: 'Grievances', Icon: ClipboardList },
  { to: '/problems/map', label: 'Problem Map', Icon: MapPinned },
];
const ANALYTICS_ITEM = { to: '/officer/analytics', label: 'Analytics', Icon: BarChart3 };
const ROLE_NAV = {
  citizen: [
    { to: '/citizen/dashboard', label: 'Dashboard', Icon: LayoutDashboard },
    { to: '/citizen/submit-problem', label: 'Report a problem', Icon: PlusCircle },
    { to: '/problems/map', label: 'Problem Map', Icon: MapPinned },
  ],
  student: [
    { to: '/university/dashboard', label: 'Workspace', Icon: LayoutDashboard },
    { to: '/problems', label: 'Problems', Icon: ListChecks },
    { to: '/problems/map', label: 'Problem Map', Icon: MapPinned },
  ],
  faculty: [
    { to: '/university/dashboard', label: 'Workspace', Icon: LayoutDashboard },
    { to: '/university/students', label: 'Students', Icon: GraduationCap },
    { to: '/problems', label: 'Problems', Icon: ListChecks },
    { to: '/problems/map', label: 'Problem Map', Icon: MapPinned },
  ],
  university_admin: [
    { to: '/university/dashboard', label: 'Workspace', Icon: LayoutDashboard },
    { to: '/university/faculty', label: 'Faculty', Icon: GraduationCap },
    { to: '/university/teams/new', label: 'Form a team', Icon: PlusCircle },
    { to: '/problems', label: 'Problems', Icon: ListChecks },
    { to: '/problems/map', label: 'Problem Map', Icon: MapPinned },
  ],
  industry: [
    { to: '/industry/dashboard', label: 'Portal', Icon: LayoutDashboard },
    { to: '/problems', label: 'Government posts', Icon: ListChecks },
    { to: '/problems/map', label: 'Problem Map', Icon: MapPinned },
  ],
};
const ROLE_LABEL = { citizen: 'Citizen', student: 'Student', faculty: 'Faculty', university_admin: 'University admin', industry: 'Industry', government: 'Government' };
const TEAM_ITEM = { to: '/officer/team', label: 'Team', Icon: Users };
const STAFF_ITEM = { to: '/officer/staff', label: 'Staff', Icon: HardHat };
const ACCOUNT_NAV = [
  { to: '/notifications', label: 'Notifications', Icon: Bell },
  { to: '/settings', label: 'Settings', Icon: Settings },
];

function NavItem({ to, label, Icon, onClick }) {
  const { t } = useTranslation();
  return (
    <NavLink
      to={to}
      onClick={onClick}
      end={to === '/problems'}
      className={({ isActive }) =>
        `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-[13px] font-semibold transition-colors ${
          isActive ? 'text-[#1D2333]' : 'text-slate-300 hover:bg-white/10 hover:text-white'
        }`
      }
      style={({ isActive }) => (isActive ? { backgroundColor: LIME } : undefined)}
    >
      <Icon size={17} />
      {t(label)}
    </NavLink>
  );
}

function Sidebar({ onNavigate }) {
  const { user, logout } = useAuth();
  const { officer, loading: officerLoading } = useOfficer();
  const navigate = useNavigate();
  const perms = officer?.permissions || [];
  const canList = perms.includes('VIEW_COMPLAINT');
  const officerItems = [
    ...(canList ? OFFICER_NAV.slice(0, 2) : []),
    ...(perms.includes('VIEW_ANALYTICS') ? [ANALYTICS_ITEM] : []),
    ...(perms.includes('MANAGE_OFFICERS') ? [TEAM_ITEM] : []),
    ...(perms.includes('MANAGE_OFFICERS') || perms.includes('MANAGE_EMPLOYEES') ? [STAFF_ITEM] : []),
    ...(canList ? OFFICER_NAV.slice(2) : []),
  ];
  const items = user?.role !== 'government' ? (ROLE_NAV[user?.role] || []) : officerLoading ? [] : !officer ? DISTRICT_NAV : officerItems;
  return (
    <div className="flex h-full flex-col bg-[#1D2333] text-white">
      <Link to="/" className="flex items-center gap-2.5 px-6 pt-6 pb-5" onClick={onNavigate}>
        <span className="flex h-9 w-9 items-center justify-center rounded-xl" style={{ backgroundColor: LIME }}>
          <Landmark size={18} className="text-[#1D2333]" />
        </span>
        <span className="text-lg font-extrabold tracking-tight">Socio Connect</span>
      </Link>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 pb-4">
        {items.map((i) => <NavItem key={i.to} {...i} onClick={onNavigate} />)}
        {user?.is_reviewer && !(user.role === 'government' && !officer) && <NavItem to="/insights" label="Platform insights" Icon={Cpu} onClick={onNavigate} />}
        {user?.is_reviewer && <NavItem to="/review/colleges" label="College reviews" Icon={ShieldCheck} onClick={onNavigate} />}
        <div className="my-3 border-t border-white/10" />
        {ACCOUNT_NAV.map((i) => <NavItem key={i.to} {...i} onClick={onNavigate} />)}
      </nav>

      <div className="m-3 rounded-2xl p-4 text-[#1D2333]" style={{ backgroundColor: LIME }}>
        <div className="text-[11px] font-bold uppercase tracking-wide opacity-70">{officer ? 'Officer' : (ROLE_LABEL[user?.role] || 'Account')}</div>
        <div className="mt-0.5 truncate text-sm font-extrabold">{user?.name}</div>
        {officer && <div className="truncate text-xs opacity-80">{officer.designation} · {officer.office?.name}</div>}
        <button
          type="button"
          onClick={() => { logout(); navigate('/'); }}
          className="mt-3 flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-[#1D2333] py-2 text-xs font-bold text-white hover:bg-black"
        >
          <LogOut size={14} /> Log out
        </button>
      </div>
    </div>
  );
}

/**
 * Page frame for every government and officer screen.
 * `tabs` is [{ key, label, count? }]; give `tab` and `onTab` to show them.
 */
export default function GovShell({ title, subtitle, actions, tabs, tab, onTab, children }) {
  const { user } = useAuth();
  const { i18n } = useTranslation();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => setOpen(false), [pathname]);
  const initials = (user?.name || 'G').split(' ').map((w) => w[0]).slice(0, 2).join('').toUpperCase();

  return (
    <div className="gov-shell flex h-screen overflow-hidden bg-[#F3F3F8] text-[#1D2333]">
      <aside className="hidden w-64 shrink-0 lg:block"><Sidebar /></aside>
      {open && (
        <div className="fixed inset-0 z-[80] lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="relative h-full w-64"><Sidebar onNavigate={() => setOpen(false)} /></aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 px-4 pt-4 sm:px-8 sm:pt-6">
          <button type="button" className="rounded-xl bg-white p-2.5 shadow-sm lg:hidden" onClick={() => setOpen(!open)} aria-label="Menu">
            {open ? <X size={18} /> : <Menu size={18} />}
          </button>
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-xl font-extrabold sm:text-2xl">{title}</h1>
            {subtitle && <p className="mt-0.5 truncate text-sm text-slate-500">{subtitle}</p>}
          </div>
          <select
            value={i18n.language?.slice(0, 2)}
            onChange={(e) => i18n.changeLanguage(e.target.value)}
            className="hidden cursor-pointer rounded-full border-0 bg-white px-3 py-2 text-xs font-semibold shadow-sm sm:block"
            aria-label="Language"
          >
            {LANGS.map(([c, n]) => <option key={c} value={c}>{n}</option>)}
          </select>
          <Link to="/notifications" className="rounded-full bg-white p-2.5 shadow-sm" aria-label="Notifications"><Bell size={17} /></Link>
          <Link to="/profile" className="flex h-10 w-10 items-center justify-center rounded-full text-xs font-extrabold text-[#1D2333]" style={{ backgroundColor: LIME }}>
            {initials}
          </Link>
        </header>

        {(tabs || actions) && (
          <div className="flex flex-wrap items-center justify-between gap-3 px-4 pt-4 sm:px-8">
            {tabs ? (
              <div className="flex max-w-full gap-1 overflow-x-auto rounded-full bg-white p-1 shadow-sm" role="tablist">
                {tabs.map((t) => (
                  <button
                    key={t.key}
                    role="tab"
                    aria-selected={tab === t.key}
                    onClick={() => onTab(t.key)}
                    className={`flex shrink-0 cursor-pointer items-center gap-2 rounded-full px-4 py-2 text-[13px] font-bold transition-colors ${
                      tab === t.key ? 'bg-[#1D2333] text-white' : 'text-slate-500 hover:text-[#1D2333]'
                    }`}
                  >
                    {t.label}
                    {t.count != null && (
                      <span className={`rounded-full px-1.5 text-[11px] ${tab === t.key ? 'bg-white/20' : 'bg-slate-100'}`}>{t.count}</span>
                    )}
                  </button>
                ))}
              </div>
            ) : <span />}
            {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
          </div>
        )}

        <main className="flex-1 overflow-y-auto scroll-smooth px-4 pb-10 pt-5 sm:px-8">
          <div className="mx-auto max-w-[1400px]">{children}</div>
        </main>
      </div>
    </div>
  );
}
