import { useState } from 'react';
import { authApi } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { Alert } from './ui';

/** Blocks the app until someone given a one-time password chooses their own. */
export default function ChangePasswordGate() {
  const { user, fetchMe, logout } = useAuth();
  const [f, setF] = useState({ current_password: '', new_password: '', again: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (!user?.must_change_password) return null;
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    if (f.new_password !== f.again) { setError('The two new passwords are not the same'); return; }
    setBusy(true); setError('');
    try {
      await authApi.changePassword({ current_password: f.current_password, new_password: f.new_password });
      await fetchMe();
    } catch (x) {
      const d = x?.response?.data?.detail;
      setError(typeof d === 'string' ? d : 'Use at least 8 characters, different from the one-time password');
    } finally { setBusy(false); }
  };
  const cls = 'w-full rounded-2xl border border-slate-200 bg-[#F8F8FC] px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#7DB4FF]';
  return (
    <div className="fixed inset-0 z-[200] flex items-center justify-center bg-[#1D2333]/70 p-4" role="dialog" aria-modal="true" aria-label="Choose a new password">
      <form onSubmit={submit} className="w-full max-w-sm space-y-3 rounded-3xl bg-white p-6 shadow-xl">
        <h2 className="text-lg font-extrabold">Choose your own password</h2>
        <p className="text-sm text-slate-500">You signed in with a one-time password. Set a new one to continue.</p>
        {error && <Alert variant="error">{error}</Alert>}
        <input type="password" required autoComplete="current-password" className={cls} placeholder="One-time password" value={f.current_password} onChange={set('current_password')} />
        <input type="password" required minLength={8} autoComplete="new-password" className={cls} placeholder="New password (8+ characters)" value={f.new_password} onChange={set('new_password')} />
        <input type="password" required minLength={8} autoComplete="new-password" className={cls} placeholder="New password again" value={f.again} onChange={set('again')} />
        <div className="flex items-center justify-between pt-1">
          <button type="button" className="text-xs font-bold text-slate-500 hover:underline" onClick={logout}>Log out</button>
          <button type="submit" disabled={busy} className="rounded-full bg-[#1D2333] px-5 py-2 text-sm font-bold text-white disabled:opacity-60">{busy ? 'Saving…' : 'Save password'}</button>
        </div>
      </form>
    </div>
  );
}
