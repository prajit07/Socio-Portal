import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Eye, EyeOff } from 'lucide-react';
import { Input } from './ui';
import { Logo } from './Navbar';

const GREEN = '#1FAE8A';

/** A password box with a show/hide eye. */
export function PasswordInput({ hint, className, ...props }) {
  const [show, setShow] = useState(false);
  return (
    <div className={className}>
      <div className="relative">
        <Input {...props} type={show ? 'text' : 'password'} />
        <button
          type="button" tabIndex={-1} aria-label={show ? 'Hide password' : 'Show password'}
          onClick={() => setShow(!show)}
          className="absolute bottom-2 right-0 cursor-pointer rounded-full p-1.5 text-slate-400 hover:text-slate-600"
        >
          {show ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </div>
      {hint && <p className="mt-1 text-xs text-ink-muted">{hint}</p>}
    </div>
  );
}

const FACES = [
  { src: '/images/avatar-1.jpg', cls: 'left-[7%] top-[70%] h-16 w-16' },
  { src: '/images/avatar-2.jpg', cls: 'left-[40%] top-[62%] h-14 w-14' },
  { src: '/images/avatar-3.jpg', cls: 'right-[7%] top-[72%] h-20 w-20' },
];

/** Left panel: a soft green shape, the welcome line and a few faces. */
function Welcome({ heading, line }) {
  return (
    <div className="relative hidden h-full overflow-hidden rounded-3xl bg-[#D9F7E8] md:block">
      <svg className="absolute inset-x-0 top-0 h-3/5 w-full" viewBox="0 0 400 300" preserveAspectRatio="none" aria-hidden="true">
        <defs>
          <linearGradient id="auth-g" x1="0" y1="0" x2="0.4" y2="1">
            <stop offset="0" stopColor="#B7CB5B" /><stop offset="0.55" stopColor="#3DB48F" /><stop offset="1" stopColor={GREEN} />
          </linearGradient>
        </defs>
        <path d="M70 0 H400 V140 C340 150 330 80 300 60 C320 110 300 190 230 210 C150 235 110 170 90 120 C70 70 110 30 70 0 Z" fill="url(#auth-g)" />
      </svg>
      <div className="absolute left-6 top-5"><Logo /></div>
      <div className="absolute inset-x-8 top-[40%] text-center">
        <h2 className="text-3xl font-extrabold text-[#2B2E2E]">{heading}</h2>
        <p className="mx-auto mt-3 max-w-xs text-xs leading-6 text-slate-600">{line}</p>
      </div>
      {FACES.map((f) => (
        <img key={f.src} src={f.src} alt="" className={`absolute rounded-full border-4 border-white object-cover shadow-xl ${f.cls}`} />
      ))}
      <div className="absolute inset-x-0 bottom-5 flex justify-center gap-1.5" aria-hidden="true">
        <span className="h-1.5 w-5 rounded-full" style={{ backgroundColor: GREEN }} /><span className="h-1.5 w-1.5 rounded-full bg-slate-300" /><span className="h-1.5 w-1.5 rounded-full bg-slate-300" />
      </div>
    </div>
  );
}

/**
 * The sign-in and sign-up frame: mint page, green shapes, one white card with a welcome panel and the form.
 * Recolours the whole page green by overriding the theme colours inside it.
 */
export default function AuthShell({ title, switchText, switchLabel, switchTo, children, heading = 'Welcome to Socio Connect!', line = 'Citizens, colleges and industry, together solving the problems around us.' }) {
  return (
    <div
      className="auth-flat relative flex min-h-screen items-center justify-center overflow-hidden bg-[#D9F7E8] px-4 py-6"
      style={{ '--color-primary': GREEN, '--color-primary-dark': '#168F71', '--color-bg-soft': '#EFFBF5' }}
    >
      <div className="pointer-events-none absolute -right-24 -top-32 h-[26rem] w-[26rem] rounded-full" style={{ backgroundColor: GREEN }} />
      <div className="pointer-events-none absolute -bottom-40 -left-32 h-[28rem] w-[28rem] rounded-full" style={{ backgroundColor: GREEN }} />
      <div className="relative grid h-[min(41rem,calc(100vh-3rem))] w-full max-w-5xl gap-6 overflow-hidden rounded-3xl bg-[#FBFBFB] p-4 shadow-2xl shadow-emerald-900/10 md:grid-cols-2 md:p-5">
        <Welcome heading={heading} line={line} />
        <div className="flex h-full min-h-0 flex-col overflow-y-auto px-1 py-2 md:px-6 [scrollbar-width:thin]">
          <div className="my-auto">
          <div className="mb-2 flex justify-center md:hidden"><Logo /></div>
          <h1 className="text-center text-3xl font-extrabold text-[#2B2E2E]">{title}</h1>
          {switchTo && (
            <p className="mt-2 text-center text-sm text-slate-600">
              {switchText}{' '}<Link to={switchTo} className="font-bold" style={{ color: GREEN }}>{switchLabel}</Link>
            </p>
          )}
          <div className="mt-6">{children}</div>
          </div>
        </div>
      </div>
    </div>
  );
}
