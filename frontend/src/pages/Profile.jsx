import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  User as UserIcon,
  Mail,
  Phone,
  ShieldCheck,
  GraduationCap,
  Building2,
  Settings,
  CheckCircle2,
  Pencil,
} from 'lucide-react';
import Navbar from '../components/Navbar';
import { useAuth } from '../context/AuthContext';
import { authApi } from '../api/client';
import { Alert, Button, Input, RoleBadge } from '../components/ui';
import { useTranslation } from 'react-i18next';

export default function Profile() {
  const { t } = useTranslation();
  const { user, setUser } = useAuth();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(user?.name || '');
  const [phone, setPhone] = useState(user?.phone || '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const initials = (user?.name || 'U')
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || '')
    .join('');

  const handleSave = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      const res = await authApi.updateProfile({ name: name.trim(), phone: phone.trim() || null });
      const updated = res.data;
      setUser(updated);
      localStorage.setItem('user', JSON.stringify(updated));
      setEditing(false);
      setSuccess(t('Profile updated successfully.'));
    } catch (err) {
      setError(err.response?.data?.detail || t('Failed to update profile.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F5F7FB]">
      <Navbar />

      <main className="mx-auto max-w-[960px] px-4 sm:px-6 lg:px-8 py-8">
        {error && <Alert variant="danger" className="mb-5">{error}</Alert>}
        {success && <Alert variant="success" className="mb-5">{success}</Alert>}

        {/* Hero Profile Header Card */}
        <div className="rounded-3xl bg-gradient-to-r from-[#DCEAFF] via-[#E8F1FF] to-white border border-blue-100/90 p-6 sm:p-8 shadow-[0_2px_12px_rgba(43,98,246,0.06)] mb-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-5">
            <div className="flex items-center gap-5">
              <div className="h-20 w-20 shrink-0 rounded-full bg-[#2B62F6] text-white text-2xl font-extrabold flex items-center justify-center shadow-[0_6px_18px_rgba(43,98,246,0.28)]">
                {initials}
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <h1 className="text-2xl font-extrabold text-slate-900">{user?.name || t('User')}</h1>
                  {user?.role && <RoleBadge role={user.role} />}
                </div>
                <p className="text-sm text-slate-600 mt-1">{user?.email}</p>
                <div className="mt-2 inline-flex items-center gap-1.5 rounded-full bg-white/80 px-3 py-1 text-xs font-semibold text-slate-700 border border-blue-100">
                  <CheckCircle2 className={`h-3.5 w-3.5 ${user?.is_email_verified ? 'text-emerald-600' : 'text-amber-500'}`} />
                  {user?.is_email_verified ? t('Verified Account') : t('Verification Pending')}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              {!editing && (
                <Button variant="secondary" size="sm" onClick={() => { setName(user?.name || ''); setPhone(user?.phone || ''); setEditing(true); }}>
                  <Pencil className="h-3.5 w-3.5" />
                  {t('Edit Profile')}
                </Button>
              )}
              <Link to="/settings">
                <Button size="sm">
                  <Settings className="h-3.5 w-3.5" />
                  {t('Account Settings')}
                </Button>
              </Link>
            </div>
          </div>
        </div>

        {/* Profile Details or Edit Form */}
        {editing ? (
          <div className="rounded-3xl bg-white border border-slate-100 p-6 shadow-[0_2px_12px_rgba(15,23,42,0.03)]">
            <h2 className="text-base font-bold text-slate-900 mb-4">{t('Update Profile Details')}</h2>
            <form onSubmit={handleSave} className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <Input label={t('Full Name')} value={name} onChange={(e) => setName(e.target.value)} required />
              <Input label={t('Phone Number')} value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+91 98765 43210" />
              <div className="sm:col-span-2 flex items-center gap-2.5 pt-2">
                <Button type="submit" loading={busy}>{t('Save Changes')}</Button>
                <Button type="button" variant="ghost" onClick={() => setEditing(false)}>{t('Cancel')}</Button>
              </div>
            </form>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <div className="rounded-3xl bg-white border border-slate-100 p-6 shadow-[0_2px_12px_rgba(15,23,42,0.03)] space-y-4">
              <h2 className="text-sm font-bold text-slate-800">{t('Personal Information')}</h2>
              <div className="space-y-3.5">
                <div className="flex items-center gap-3">
                  <div className="h-9 w-9 rounded-xl bg-blue-50 text-[#2B62F6] flex items-center justify-center shrink-0">
                    <UserIcon className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <p className="text-[11px] text-slate-400">{t('Full Name')}</p>
                    <p className="text-sm font-semibold text-slate-800 truncate">{user?.name || '—'}</p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <div className="h-9 w-9 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
                    <Mail className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <p className="text-[11px] text-slate-400">{t('Email Address')}</p>
                    <p className="text-sm font-semibold text-slate-800 truncate">{user?.email || '—'}</p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <div className="h-9 w-9 rounded-xl bg-violet-50 text-violet-600 flex items-center justify-center shrink-0">
                    <Phone className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <p className="text-[11px] text-slate-400">{t('Phone')}</p>
                    <p className="text-sm font-semibold text-slate-800 truncate">{user?.phone || t('Not provided')}</p>
                  </div>
                </div>
              </div>
            </div>

            <div className="rounded-3xl bg-white border border-slate-100 p-6 shadow-[0_2px_12px_rgba(15,23,42,0.03)] space-y-4">
              <h2 className="text-sm font-bold text-slate-800">{t('Account & Role Details')}</h2>
              <div className="space-y-3.5">
                <div className="flex items-center gap-3">
                  <div className="h-9 w-9 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center shrink-0">
                    <ShieldCheck className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <p className="text-[11px] text-slate-400">{t('Role')}</p>
                    <p className="text-sm font-semibold text-slate-800 capitalize">{user?.role?.replace('_', ' ') || '—'}</p>
                  </div>
                </div>
                {user?.department && (
                  <div className="flex items-center gap-3">
                    <div className="h-9 w-9 rounded-xl bg-cyan-50 text-cyan-600 flex items-center justify-center shrink-0">
                      <GraduationCap className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-[11px] text-slate-400">{t('Department / Roll No.')}</p>
                      <p className="text-sm font-semibold text-slate-800 truncate">
                        {user.department}{user.roll_number ? ` · ${user.roll_number}` : ''}
                      </p>
                    </div>
                  </div>
                )}
                <div className="flex items-center gap-3">
                  <div className="h-9 w-9 rounded-xl bg-slate-100 text-slate-600 flex items-center justify-center shrink-0">
                    <Building2 className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <p className="text-[11px] text-slate-400">{t('Member Since')}</p>
                    <p className="text-sm font-semibold text-slate-800">
                      {user?.created_at ? new Date(user.created_at).toLocaleDateString() : t('Active Member')}
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
