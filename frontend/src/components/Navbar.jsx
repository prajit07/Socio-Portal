import { useState, useRef, useEffect } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Globe, ChevronDown, Check, User, LogOut } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTranslation } from 'react-i18next';
import { useOfficer } from '../lib/useOfficer';

const roleLabels = {
  citizen: 'Citizen',
  student: 'Student',
  faculty: 'Faculty Mentor',
  university_admin: 'University',
  industry: 'Industry',
  government: 'Government',
};

const navItems = {
  citizen: [
    { path: '/citizen/dashboard', label: 'My Problems' },
    { path: '/citizen/submit-problem', label: 'Report Problem' },
  ],
  student: [
    { path: '/university/dashboard', label: 'Workspace' },
    { path: '/problems', label: 'Problems' },
  ],
  faculty: [
    { path: '/university/dashboard', label: 'Workspace' },
    { path: '/problems', label: 'Problems' },
  ],
  university_admin: [
    { path: '/university/dashboard', label: 'Workspace' },
    { path: '/university/teams/new', label: 'Form Team' },
    { path: '/problems', label: 'Problems' },
  ],
  industry: [
    { path: '/industry/dashboard', label: 'Portal' },
    { path: '/problems', label: 'Government Posts' },
  ],
  government: [
    { path: '/gov/dashboard', label: 'Dashboard' },
    { path: '/gov/post-problem', label: 'Post Problem' },
    { path: '/gov/analytics', label: 'Analytics' },
    { path: '/gov/impact-reports', label: 'Impact Reports' },
    { path: '/problems', label: 'Problems' },
    { path: '/map', label: 'Map' },
  ],
};

const officerNav = [
  { path: '/officer/dashboard', label: 'My Office' },
  { path: '/officer/grievances', label: 'Grievances' },
];

// Guests only see totals on the landing page, so they have no problem links.
const publicNavItems = [];

export function Logo() {
  return (
    <Link to="/" className="flex items-center" aria-label="Socio Connect">
      <img
        src="/logo.png"
        alt="Socio Connect"
        className="h-14 w-auto object-contain"
      />
    </Link>
  );
}

export default function Navbar() {
  const { user, logout, devBypass } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [langOpen, setLangOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const langRef = useRef(null);
  const userMenuRef = useRef(null);
  const { t, i18n } = useTranslation();

  useEffect(() => {
    const onDocClick = (e) => {
      if (langRef.current && !langRef.current.contains(e.target)) setLangOpen(false);
      if (userMenuRef.current && !userMenuRef.current.contains(e.target)) setUserMenuOpen(false);
    };
    const onKey = (e) => {
      if (e.key === 'Escape') {
        setLangOpen(false);
        setUserMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, []);

  const { officer } = useOfficer();
  const items = user ? (user.role === 'government' && officer ? officerNav : navItems[user.role] || []) : publicNavItems;

  const languages = [
    { code: 'en', name: 'English' },
    { code: 'hi', name: 'हिंदी' },
    { code: 'ta', name: 'தமிழ்' },
    { code: 'te', name: 'తెలుగు' },
    { code: 'ml', name: 'മലയാളം' },
    { code: 'kn', name: 'ಕನ್ನಡ' },
    { code: 'mr', name: 'मराठी' },
    { code: 'bn', name: 'বাংলা' },
    { code: 'gu', name: 'ગુજરાતી' },
    { code: 'pa', name: 'ਪੰਜਾਬੀ' },
  ];

  const handleLogout = () => {
    logout();
    navigate('/');
  };

  const isActive = (path) =>
    location.pathname === path || (path !== '/' && location.pathname.startsWith(path));

  const initials = (user?.name || 'U')
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || '')
    .join('');

  return (
    <nav data-site-nav className="sticky top-0 z-50 h-[76px] bg-white/95 backdrop-blur-md border-b border-slate-100 shadow-[0_1px_8px_rgba(15,23,42,0.03)]">
      <div className="mx-auto flex h-full max-w-[1360px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        <div className="flex items-center gap-8">
          <Logo />
          <div className="hidden md:flex items-center gap-6">
            {items.map((item) => {
              const active = isActive(item.path);
              return (
                <Link
                  key={item.path}
                  to={item.path}
                  className={`relative py-2 text-sm font-semibold transition-colors ${
                    active ? 'text-[#2B62F6]' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {t(item.label)}
                  {active && (
                    <span className="absolute inset-x-0 -bottom-[1px] h-[2px] rounded-full bg-[#2B62F6]" />
                  )}
                </Link>
              );
            })}
          </div>
        </div>

        <div className="hidden md:flex items-center gap-2.5">
          <div className="relative" ref={langRef}>
            <button
              type="button"
              onClick={() => setLangOpen((v) => !v)}
              aria-expanded={langOpen}
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-700 hover:border-blue-200 hover:bg-slate-50 transition-colors cursor-pointer"
            >
              <Globe className="h-3.5 w-3.5 text-[#2B62F6]" />
              <span>{languages.find((l) => l.code === i18n.resolvedLanguage)?.name || 'English'}</span>
              <ChevronDown className={`h-3.5 w-3.5 text-slate-400 transition-transform ${langOpen ? 'rotate-180' : ''}`} />
            </button>

            {langOpen && (
              <div className="absolute right-0 mt-2 w-44 rounded-2xl bg-white border border-slate-100 shadow-[0_12px_32px_rgba(15,23,42,0.12)] p-1.5 z-50">
                {languages.map((l) => {
                  const active = i18n.resolvedLanguage === l.code;
                  return (
                    <button
                      key={l.code}
                      type="button"
                      onClick={() => {
                        i18n.changeLanguage(l.code);
                        setLangOpen(false);
                      }}
                      className={`w-full flex items-center justify-between rounded-xl px-3 py-2 text-xs font-semibold transition-colors cursor-pointer ${
                        active
                          ? 'bg-[#EFF5FF] text-[#2B62F6]'
                          : 'text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      <span>{l.name}</span>
                      {active && <Check className="h-3.5 w-3.5 text-[#2B62F6]" />}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {user && <Link
            to="/problems/map"
            className={`relative py-2 text-sm font-semibold transition-colors ${
              isActive('/problems/map')
                ? 'text-[#2B62F6]'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            {t('Problem Map')}
          </Link>}

          {!user ? (
            <>
              <Link to="/login">
                <button className="rounded-full border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors cursor-pointer">
                  {t('Log in')}
                </button>
              </Link>
              <Link to="/register">
                <button className="rounded-full bg-[#2B62F6] px-5 py-2 text-xs font-semibold text-white hover:bg-[#1E50D8] shadow-[0_2px_10px_rgba(43,98,246,0.22)] transition-colors cursor-pointer">
                  {t('Get Started')}
                </button>
              </Link>
            </>
          ) : (
            <>
              {devBypass && (
                <span
                  className="hidden lg:inline rounded-full bg-amber-100 px-2.5 py-1 text-[11px] font-bold text-amber-800"
                  title="DEV_BYPASS_AUTH is on — login is skipped"
                >
                  Dev mode
                </span>
              )}

              {/* User Pill Dropdown (Profile & Log out) */}
              <div className="relative" ref={userMenuRef}>
                <button
                  type="button"
                  onClick={() => setUserMenuOpen((v) => !v)}
                  aria-expanded={userMenuOpen}
                  className="flex items-center gap-2 rounded-full border border-slate-200/90 bg-slate-50/70 pl-1 pr-3 py-1 hover:bg-slate-100 hover:border-blue-200 transition-colors cursor-pointer"
                >
                  <span className="h-7 w-7 rounded-full bg-[#2B62F6] text-white text-[11px] font-bold flex items-center justify-center">
                    {initials}
                  </span>
                  <span className="hidden lg:inline text-xs font-semibold text-slate-700">
                    {user.name?.split(' ')[0]} · <span className="text-[#2B62F6]">{t(roleLabels[user.role] || user.role)}</span>
                  </span>
                  <ChevronDown className={`h-3.5 w-3.5 text-slate-400 transition-transform ${userMenuOpen ? 'rotate-180' : ''}`} />
                </button>

                {userMenuOpen && (
                  <div className="absolute right-0 mt-2 w-52 rounded-2xl bg-white border border-slate-100 shadow-[0_12px_32px_rgba(15,23,42,0.12)] p-1.5 z-50">
                    <div className="px-3 py-2 border-b border-slate-100 mb-1">
                      <p className="text-xs font-bold text-slate-900 truncate">{user.name}</p>
                      <p className="text-[11px] text-slate-400 truncate">{user.email}</p>
                    </div>
                    <Link
                      to="/profile"
                      onClick={() => setUserMenuOpen(false)}
                      className="w-full flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-[#EFF5FF] hover:text-[#2B62F6] transition-colors"
                    >
                      <User className="h-3.5 w-3.5" />
                      <span>{t('Profile')}</span>
                    </Link>
                    <button
                      type="button"
                      onClick={() => {
                        setUserMenuOpen(false);
                        handleLogout();
                      }}
                      className="w-full flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      <span>{t('Log out')}</span>
                    </button>
                  </div>
                )}
              </div>

              {/* Notifications & Settings on far right */}
              <Link
                to="/notifications"
                className="h-9 w-9 rounded-full border border-slate-200/90 bg-white flex items-center justify-center text-slate-600 hover:text-[#2B62F6] hover:border-blue-200 transition-colors"
                aria-label="Notifications"
                title={t('Notifications')}
              >
                <svg className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M14.857 17.082a23.848 23.848 0 005.454-1.31A8.967 8.967 0 0118 9.75v-.7V9A6 6 0 006 9v.75a8.967 8.967 0 01-2.312 6.022c1.733.64 3.56 1.085 5.455 1.31m5.714 0a24.255 24.255 0 01-5.714 0m5.714 0a3 3 0 11-5.714 0" />
                </svg>
              </Link>
              <Link
                to="/settings"
                className="h-9 w-9 rounded-full border border-slate-200/90 bg-white flex items-center justify-center text-slate-600 hover:text-[#2B62F6] hover:border-blue-200 transition-colors"
                aria-label="Settings"
                title={t('Settings')}
              >
                <svg className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9.594 3.94c.09-.542.56-.94 1.11-.94h2.593c.55 0 1.02.398 1.11.94l.213 1.281c.063.374.313.686.645.87.074.04.147.083.22.127.324.196.72.257 1.075.124l1.217-.456a1.125 1.125 0 011.37.49l1.296 2.247a1.125 1.125 0 01-.26 1.431l-1.003.827c-.265.217-.384.526-.322.838a6.82 6.82 0 010 .582c-.062.312.057.62.322.838l1.003.827c.407.336.54.872.26 1.43l-1.296 2.247a1.125 1.125 0 01-1.37.491l-1.217-.456c-.355-.133-.75-.072-1.076.124a6.2 6.2 0 01-.22.128c-.331.183-.581.495-.644.869l-.213 1.28c-.09.543-.56.941-1.11.941h-2.594c-.55 0-1.02-.398-1.11-.94l-.213-1.281c-.063-.374-.313-.686-.645-.87a6.2 6.2 0 01-.22-.127c-.324-.196-.72-.257-1.075-.124l-1.217.456a1.125 1.125 0 01-1.37-.49l-1.296-2.247a1.125 1.125 0 01.26-1.431l1.004-.827c.265-.217.384-.526.322-.838a6.82 6.82 0 010-.582c.062-.312-.057-.62-.322-.838l-1.003-.827a1.125 1.125 0 01-.26-1.43l1.296-2.247a1.125 1.125 0 011.37-.491l1.217.456c.355.133.75.072 1.076-.124.072-.044.146-.087.22-.128.331-.183.581-.495.644-.869l.213-1.281z" />
                  <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                </svg>
              </Link>
            </>
          )}
        </div>

        <button className="md:hidden h-9 w-9 rounded-full border border-slate-200 flex items-center justify-center text-slate-700" onClick={() => setOpen((v) => !v)} aria-label="Menu">
          <svg className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
      </div>

      {open && (
        <div className="md:hidden border-t border-line bg-white px-4 py-3 space-y-1">
          {devBypass && user && (
            <div className="mb-2 rounded bg-amber-100 px-2 py-1 text-xs font-bold text-amber-800">
              Dev mode · login bypassed
            </div>
          )}
          <div className="pb-2">
            <select 
              value={i18n.resolvedLanguage} 
              onChange={(e) => i18n.changeLanguage(e.target.value)}
              className="w-full text-sm font-semibold bg-bg-soft border border-line rounded px-3 py-2 focus:outline-none"
            >
              {languages.map((l) => (
                <option key={l.code} value={l.code}>{l.name}</option>
              ))}
            </select>
          </div>
          {items.map((item) => (
            <Link
              key={item.path}
              to={item.path}
              onClick={() => setOpen(false)}
              className={`block rounded-btn px-3 py-2 text-sm font-semibold ${isActive(item.path) ? 'bg-bg-soft text-primary' : 'text-ink-soft'}`}
            >
              {t(item.label)}
            </Link>
          ))}
          {!user ? (
            <div className="flex gap-2 pt-2">
              <Link to="/login" onClick={() => setOpen(false)} className="flex-1">
                <button className="w-full rounded-btn border border-line-soft px-4 py-2 text-sm font-bold">{t('Log in')}</button>
              </Link>
              <Link to="/register" onClick={() => setOpen(false)} className="flex-1">
                <button className="w-full rounded-btn bg-primary px-4 py-2 text-sm font-bold text-white">{t('Get Started')}</button>
              </Link>
            </div>
           ) : (
            <>
              <Link
                to="/settings"
                onClick={() => setOpen(false)}
                className="flex items-center gap-2 rounded-btn px-3 py-2 text-sm font-semibold text-ink-soft hover:bg-bg-soft"
              >
                <svg className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9.594 3.94c.09-.542.56-.94 1.11-.94h2.593c.55 0 1.02.398 1.11.94l.213 1.281c.063.374.313.686.645.87.074.04.147.083.22.127.324.196.72.257 1.075.124l1.217-.456a1.125 1.125 0 011.37.49l1.296 2.247a1.125 1.125 0 01-.26 1.431l-1.003.827c-.265.217-.384.526-.322.838a6.82 6.82 0 010 .582c-.062.312.057.62.322.838l1.003.827c.407.336.54.872.26 1.43l-1.296 2.247a1.125 1.125 0 01-1.37.491l-1.217-.456c-.355-.133-.75-.072-1.076.124a6.2 6.2 0 01-.22.128c-.331.183-.581.495-.644.869l-.213 1.28c-.09.543-.56.941-1.11.941h-2.594c-.55 0-1.02-.398-1.11-.94l-.213-1.281c-.063-.374-.313-.686-.645-.87a6.2 6.2 0 01-.22-.127c-.324-.196-.72-.257-1.075-.124l-1.217.456a1.125 1.125 0 01-1.37-.49l-1.296-2.247a1.125 1.125 0 01.26-1.431l1.004-.827c.265-.217.384-.526.322-.838a6.82 6.82 0 010-.582c.062-.312-.057-.62-.322-.838l-1.003-.827a1.125 1.125 0 01-.26-1.43l1.296-2.247a1.125 1.125 0 011.37-.491l1.217.456c.355.133.75.072 1.076-.124.072-.044.146-.087.22-.128.331-.183.581-.495.644-.869l.213-1.281z" />
                  <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                </svg>
                {t('Settings')}
              </Link>
              <button onClick={handleLogout} className="w-full rounded-btn border border-line-soft px-4 py-2 text-sm font-bold">
                {t('Log out')}
              </button>
            </>
          )}
        </div>
      )}
    </nav>
  );
}
