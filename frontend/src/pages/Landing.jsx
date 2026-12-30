import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import Navbar from '../components/Navbar';
import WhatsAppReport from '../components/WhatsAppReport';
import { Eye, Users, Building2, Landmark, Brain, Copy, Route, History, ArrowUpRight, MessageCircle, MapPin, Lightbulb, BarChart3, Handshake, GraduationCap, Megaphone } from 'lucide-react';
import { Logo } from '../components/Navbar';
import { useAuth } from '../context/AuthContext';
import { useTranslation } from 'react-i18next';
import { homeForRole } from '../lib/routes';
import { problemsApi } from '../api/client';

const steps = [
  {
    n: '01',
    title: 'Citizen reports a problem',
    body: 'Upload photos, video, voice or text with a location. No expertise needed — just describe what is wrong.',
  },
  {
    n: '02',
    title: 'AI validates & routes',
    body: 'AI sets the category and priority, checks for duplicates and sends the problem to the people who can solve it.',
  },
  {
    n: '03',
    title: 'Solvers collaborate',
    body: 'University teams draft proposals; industry funds and co-develops through prototype, pilot and implementation.',
  },
  {
    n: '04',
    title: 'Government tracks impact',
    body: 'A live dashboard aggregates every stage — from report to measurable social impact.',
  },
];

const ICONS = [Brain, Route, Copy, History];
const features = [
  { title: 'AI Categorization', body: 'Automatic tagging against a 12-domain taxonomy with confidence scores.' },
  { title: 'Smart Routing', body: 'AI sends each problem to students and government, or to government only.' },
  { title: 'Duplicate Detection', body: 'Token-similarity checks flag repeats before they clutter the system.' },
  { title: 'Full Traceability', body: 'Status timelines from submission to implementation, visible to all actors.' },
];

export default function Landing() {
  const { user } = useAuth();
  const { t } = useTranslation();
  const [stats, setStats] = useState(null);

  useEffect(() => {
    let cancelled = false;
    // Guests get totals only, never problem details.
    problemsApi.stats()
      .then((res) => { if (!cancelled) setStats(res.data); })
      .catch(() => { /* the page works without totals */ });
    return () => { cancelled = true; };
  }, []);

  const total = (key) => (stats ? stats[key].toLocaleString() : '—');
  const primary = user
    ? { to: homeForRole(user.role), label: t('Go to Dashboard') }
    : { to: '/register', label: t('Get Started') };
  const secondary = user ? { to: '/problems', label: t('Browse Problems') } : { to: '/login', label: t('Sign In') };

  const GREEN = '#1FAE8A';
  const pillars = [
    { icon: Eye, title: 'Citizens see it fixed', body: 'Report once, follow every step until the problem is resolved.' },
    { icon: Users, title: 'Colleges bring talent', body: 'Faculty and students take up real problems from their own district.' },
    { icon: Building2, title: 'Industry backs solutions', body: 'Startups and companies fund prototypes, pilots and roll-outs.' },
  ];
  const solutions = [
    { icon: MessageCircle, title: 'Report anywhere', body: 'On the web, or on WhatsApp with photos, voice and location.' },
    { icon: Brain, title: 'AI routing', body: 'Category, priority and the right office or college, set automatically.' },
    { icon: GraduationCap, title: 'College teams', body: 'Verified colleges match problems to departments and expertise.' },
    { icon: BarChart3, title: 'Live impact tracking', body: 'Government dashboards from report to measured outcome.' },
  ];
  const join = [
    { icon: Megaphone, title: 'For citizens', body: 'Raise a problem with no account, and get updates on your phone.' },
    { icon: Lightbulb, title: 'For colleges', body: 'Turn student projects into real solutions for your district.' },
    { icon: Handshake, title: 'For industry and government', body: 'Fund, pilot and track what works, with every step visible.' },
  ];
  const ring = [steps[0], steps[1], steps[2], steps[3]];
  const Step = ({ s: st, right }) => (
    <div className={`flex gap-4 ${right ? 'lg:flex-row-reverse lg:text-right' : ''}`}>
      <span className="flex h-11 w-11 flex-none items-center justify-center rounded-full bg-primary text-sm font-bold text-white">{st.n}</span>
      <div>
        <h3 className="text-lg font-bold text-[#2B2E2E]">{t(st.title)}</h3>
        <p className="mt-1 text-sm text-ink-soft">{t(st.body)}</p>
      </div>
    </div>
  );
  const h2 = 'text-3xl font-extrabold text-[#2B2E2E] sm:text-4xl';

  return (
    <div className="landing-green min-h-screen bg-white" style={{ '--color-primary': GREEN, '--color-primary-dark': '#168F71', '--color-bg-soft': '#EFFBF5' }}>
      <Navbar />

      {/* Hero */}
      <section className="mx-auto max-w-[1280px] px-4 sm:px-6 lg:px-8 pt-4">
        <div className="relative overflow-hidden rounded-[2rem] bg-[#0F5D4A] text-white">
          <img src="/images/landing-hero.svg" alt="" className="absolute inset-0 h-full w-full object-cover" />
          <div className="absolute inset-0 bg-gradient-to-b from-[#0B4A3B]/70 via-[#0B4A3B]/30 to-transparent" />
          <div className="relative flex min-h-[34rem] flex-col items-center px-6 pt-16 text-center sm:pt-20">
            <p className="text-sm font-semibold uppercase tracking-widest text-emerald-100">{t('Societal Innovation Collaboration Portal')}</p>
            <h1 className="mt-4 max-w-3xl text-4xl font-extrabold leading-tight !text-white sm:text-6xl">
              {t('Turn community problems into')} {t('collective solutions')}
            </h1>
            <p className="mt-5 max-w-xl text-base text-white/90 sm:text-lg">
              {t('A civic-tech platform where citizens report local issues, universities propose solutions, and industry & government turn them into real-world impact.')}
            </p>
            <div className="mt-7 flex flex-wrap justify-center gap-3">
              <Link to={primary.to} style={{ color: '#0F5D4A' }} className="inline-flex items-center gap-2 rounded-full bg-white px-6 py-3 text-sm font-bold shadow hover:bg-emerald-50">
                {primary.label} <ArrowUpRight size={16} />
              </Link>
              <Link to={secondary.to} className="inline-flex items-center rounded-full border border-white/70 px-6 py-3 text-sm font-bold text-white hover:bg-white/10">
                {secondary.label}
              </Link>
            </div>
            <div className="mt-auto flex w-full flex-wrap items-end justify-between gap-4 pb-6 pt-12 text-left">
              <div className="text-sm font-semibold text-white drop-shadow">{t('Break free from')}<br />{t('unresolved problems')}</div>
              <div className="rounded-2xl bg-white/20 px-5 py-4 backdrop-blur-md">
                <div className="text-xs text-white/90">{t('Problems reported')}</div>
                <div className="flex items-center gap-3">
                  <span className="flex -space-x-2">{['1', '2', '3'].map((n) => <img key={n} src={`/images/avatar-${n}.jpg`} alt="" className="h-8 w-8 rounded-full border-2 border-white object-cover" />)}</span>
                  <span className="text-3xl font-extrabold">{total('total_problems')}</span>
                  <span className="text-xs text-white/90">{total('resolved_problems')} {t('Resolved')}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Why it matters */}
      <section className="mx-auto max-w-[1100px] px-4 sm:px-6 py-20 text-center">
        <h2 className={h2}>{t('Why it matters')}</h2>
        <p className="mx-auto mt-3 max-w-2xl text-ink-soft">{t('Local problems stay unsolved when nobody connects the people who feel them with the people who can fix them.')}</p>
        <div className="mt-10 grid overflow-hidden rounded-3xl bg-[#F1FBF6] text-left sm:grid-cols-3">
          {pillars.map((p, i) => (
            <div key={p.title} className={`flex min-h-[15rem] flex-col p-7 ${i === 1 ? 'bg-[#E5F7EC] sm:flex-col-reverse' : ''}`}>
              <span className="flex h-11 w-11 flex-none items-center justify-center rounded-full bg-primary text-white"><p.icon size={20} /></span>
              <div className={i === 1 ? '' : 'mt-auto'}>
                <h3 className="text-lg font-bold text-[#2B2E2E]">{t(p.title)}</h3>
                <p className="mt-2 text-sm text-ink-soft">{t(p.body)}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Our solutions */}
      <section className="mx-auto grid max-w-[1100px] items-center gap-10 px-4 sm:px-6 pb-20 md:grid-cols-[2fr_3fr]">
        <div className="relative overflow-hidden rounded-3xl">
          <img src="/images/landing-solutions.svg" alt="" className="h-[26rem] w-full object-cover" />
          <div className="absolute bottom-4 left-4 rounded-xl bg-white px-4 py-2 shadow">
            <div className="text-lg font-extrabold text-[#2B2E2E]">{total('total_problems')}</div>
            <div className="text-xs text-ink-soft">{t('Problems reported by citizens')}</div>
          </div>
        </div>
        <div>
          <h2 className={h2}>{t('Our solutions')}</h2>
          <p className="mt-3 text-ink-soft">{t('One platform from the first complaint to the final outcome.')}</p>
          <div className="mt-8 grid gap-6 sm:grid-cols-2">
            {solutions.map((x) => (
              <div key={x.title}>
                <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#E3F6EC] text-primary"><x.icon size={18} /></span>
                <h3 className="mt-3 font-bold text-[#2B2E2E]">{t(x.title)}</h3>
                <p className="mt-1 text-sm text-ink-soft">{t(x.body)}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Local people can report without an account */}
      <WhatsAppReport />

      {/* Proven process */}
      <section className="mx-auto max-w-[1100px] px-4 sm:px-6 py-20">
        <div className="rounded-[2rem] bg-[#F4FBF7] px-6 py-14 sm:px-12">
          <h2 className={`text-center ${h2}`}>{t('How it works')}</h2>
          <p className="mt-3 text-center text-ink-soft">{t('Four steps from a local complaint to measurable change.')}</p>
          <div className="mt-12 grid items-center gap-8 lg:grid-cols-[1fr_16rem_1fr]">
            <div className="space-y-12"><Step s={ring[0]} /><Step s={ring[2]} /></div>
            <img src="/images/landing-process.svg" alt="" className="mx-auto hidden h-[26rem] w-64 rounded-t-full object-cover lg:block" />
            <div className="space-y-12"><Step s={ring[1]} right /><Step s={ring[3]} right /></div>
          </div>
        </div>
      </section>

      {/* Built for every actor */}
      <section className="mx-auto max-w-[1100px] px-4 sm:px-6 pb-20">
        <h2 className={`text-center ${h2}`}>{t('Built for every actor')}</h2>
        <div className="mt-10 grid grid-cols-1 gap-8 sm:grid-cols-2">
          {features.map((f, i) => {
            const Icon = ICONS[i % ICONS.length];
            return (
              <div key={f.title} className="flex gap-4">
                <span className="flex h-11 w-11 flex-none items-center justify-center rounded-xl bg-[#E3F6EC] text-primary"><Icon size={20} /></span>
                <div>
                  <h3 className="font-bold text-[#2B2E2E]">{t(f.title)}</h3>
                  <p className="mt-1 text-sm text-ink-soft">{t(f.body)}</p>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Join the movement */}
      <section className="mx-auto max-w-[1100px] px-4 sm:px-6 pb-20">
        <h2 className={`text-center ${h2}`}>{t('Join the movement')}</h2>
        <p className="mt-3 text-center text-ink-soft">{t('Whoever you are, there is a place for you here.')}</p>
        <div className="mt-10 grid items-center gap-6 md:grid-cols-2">
          <div className="space-y-3">
            {join.map((j) => (
              <div key={j.title} className="flex gap-3 rounded-2xl border border-line bg-white p-4 shadow-sm">
                <span className="flex h-10 w-10 flex-none items-center justify-center rounded-full bg-[#E3F6EC] text-primary"><j.icon size={18} /></span>
                <div>
                  <h3 className="font-bold text-[#2B2E2E]">{t(j.title)}</h3>
                  <p className="mt-0.5 text-sm text-ink-soft">{t(j.body)}</p>
                </div>
              </div>
            ))}
          </div>
          <img src="/images/landing-join.svg" alt="" className="h-72 w-full rounded-3xl object-cover" />
        </div>
      </section>

      {/* CTA */}
      <section className="mx-auto max-w-[1100px] px-4 sm:px-6 pb-20">
        <div className="rounded-[2rem] bg-gradient-to-br from-[#3FAE5A] to-[#1B8E5E] px-6 py-16 text-center text-white">
          <h2 className="text-3xl font-extrabold !text-white sm:text-4xl">{t('Report a problem today')}</h2>
          <p className="mx-auto mt-3 max-w-xl text-emerald-50">{t('Your community knows what needs fixing. Help us route it to the people who can solve it.')}</p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            {user ? (
              <>
                <Link to={homeForRole(user.role)} style={{ color: '#0F5D4A' }} className="rounded-full bg-white px-6 py-3 text-sm font-bold">{t('Go to Dashboard')}</Link>
                <Link to="/problems" className="rounded-full border border-white/60 px-6 py-3 text-sm font-bold text-white">{t('Browse Problems')}</Link>
              </>
            ) : (
              <>
                <Link to="/register" style={{ color: '#0F5D4A' }} className="rounded-full bg-white px-6 py-3 text-sm font-bold">{t('Create Account')}</Link>
                <Link to="/login" className="rounded-full border border-white/60 px-6 py-3 text-sm font-bold text-white">{t('Sign In')}</Link>
              </>
            )}
          </div>
        </div>
      </section>

      <footer className="border-t border-line bg-[#F4FBF7] py-10">
        <div className="mx-auto grid max-w-[1100px] gap-8 px-4 sm:px-6 text-sm text-ink-soft sm:grid-cols-[2fr_1fr_1fr_1fr]">
          <div><Logo /><p className="mt-3 max-w-xs">{t('Citizens, colleges, industry and government solving local problems together.')}</p></div>
          <div><h4 className="mb-2 font-bold text-[#2B2E2E]">{t('Platform')}</h4><ul className="space-y-1"><li><Link to="/register">{t('Create Account')}</Link></li><li><Link to="/login">{t('Sign In')}</Link></li></ul></div>
          <div><h4 className="mb-2 font-bold text-[#2B2E2E]">{t('Who it is for')}</h4><ul className="space-y-1"><li>{t('Citizens')}</li><li>{t('Colleges')}</li><li>{t('Industry')}</li></ul></div>
          <div><h4 className="mb-2 font-bold text-[#2B2E2E]">{t('Report')}</h4><ul className="space-y-1"><li>{t('On WhatsApp')}</li><li>{t('On the web')}</li></ul></div>
        </div>
        <div className="mx-auto mt-8 max-w-[1100px] px-4 sm:px-6 text-xs text-ink-muted">© {new Date().getFullYear()} Socio Connect — Societal Innovation Collaboration Portal.</div>
      </footer>
    </div>
  );
}
