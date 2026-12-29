import { useState, useRef, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { authApi } from '../api/client';
import { homeForRole } from '../lib/routes';
import { Button, Input, Alert, Card } from '../components/ui';
import { Logo } from '../components/Navbar';
import { useTranslation } from 'react-i18next';

export default function Login() {
  const { t } = useTranslation();
  const { login, user, loginWithOtp } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [notRegistered, setNotRegistered] = useState(false);
  const [loading, setLoading] = useState(false);
  const [needCode, setNeedCode] = useState(false); // first sign-in of a faculty member or college head
  const [code, setCode] = useState('');
  const [devCode, setDevCode] = useState('');
  const submittingRef = useRef(false);

  // Already signed in (real session or dev bypass auto-login): skip the login screen.
  useEffect(() => {
    if (user) navigate(homeForRole(user.role), { replace: true });
  }, [user, navigate]);

  const handleCredentials = async (e) => {
    e.preventDefault();
    if (submittingRef.current) return; // guard against double-submit
    submittingRef.current = true;
    setError('');
    setNotRegistered(false);
    setLoading(true);
    try {
      // Password-only sign-in: POST /auth/login verifies the password and returns
      // the JWT directly — no OTP / two-step verification step.
      await login(email.trim(), password);
    } catch (err) {
      if (err.response?.status === 403 && String(err.response.data?.detail || '').startsWith('email_not_verified')) {
        // First sign-in: the one-time code proves the official college mailbox.
        try {
          const r = await authApi.loginRequestCode(email.trim(), password);
          setDevCode(r.data?.dev_code || '');
          setNeedCode(true);
        } catch (e2) {
          setError(e2.response?.data?.detail || t('Could not send the code. Try again.'));
        }
      } else if (err.response?.status === 404) {
        setNotRegistered(true);
      } else if (err.response) {
        // The server's messages are translation keys where we have them.
        const detail = err.response.data?.detail;
        setError(typeof detail === 'string' ? t(detail) : t('Invalid email or password.'));
      } else {
        setError(t('Cannot reach the server. Is the backend running on :8000? Check the Network tab for a CORS/connection error.'));
      }
    } finally {
      setLoading(false);
      submittingRef.current = false;
    }
  };

  const handleCode = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await loginWithOtp(email.trim(), code);
    } catch (err) {
      setError(err.response?.data?.detail || t('Invalid or expired code.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-bg-soft flex flex-col">
      <div className="flex items-center justify-between px-6 h-[72px] border-b border-line bg-white">
        <Logo />
        <Link to="/register" className="text-sm font-semibold text-primary hover:text-primary-dark">
          {t('Create account')}
        </Link>
      </div>

      <div className="flex flex-1 items-center justify-center px-4 py-12">
        <Card className="w-full max-w-md">
          <div className="mb-6">
            <h1 className="text-2xl font-extrabold text-primary-navy">{t('Welcome back')}</h1>
            <p className="mt-1 text-sm text-ink-soft">{t('Sign in to continue to your portal.')}</p>
          </div>

          {error && <Alert variant="danger" className="mb-4">{error}</Alert>}
          {notRegistered && (
            <Alert variant="warning" className="mb-4">
              {t('No account found with this email. Please register first.')}{' '}
              <Link to="/register" className="font-semibold text-primary hover:underline">
                {t('Create an account')}
              </Link>
            </Alert>
          )}

          {needCode ? (
            <form onSubmit={handleCode} className="space-y-4">
              <Alert variant="info">{t('We sent a 6-digit code to')} <b>{email}</b>. {t('Enter it to confirm this is your official college e-mail.')}</Alert>
              {devCode && <Alert variant="info" className="text-xs font-mono">{t('DEV MODE: Use this code:')} <b>{devCode}</b></Alert>}
              <Input label={t('Verification Code')} value={code} inputMode="numeric" required
                onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} placeholder={t('6-digit code')} />
              <Button type="submit" className="w-full" size="lg" loading={loading}>{t('Verify & Sign In')}</Button>
              <button type="button" className="w-full text-center text-sm text-ink-muted hover:underline" onClick={() => { setNeedCode(false); setCode(''); }}>{t('Back')}</button>
            </form>
          ) : (
          <form onSubmit={handleCredentials} className="space-y-4">
            <Input
              label={t("Email")}
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={t("Enter your email")}
            />
            <Input
              label={t("Password")}
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={t("Enter your password")}
            />
            <Button type="submit" className="w-full" size="lg" loading={loading} disabled={loading}>
              {t('Sign In')}
            </Button>
          </form>
          )}

          <p className="mt-6 text-center text-sm text-ink-muted">
            {t('New here?')} {' '}
            <Link to="/register" className="font-semibold text-primary hover:underline">
              {t('Create an account')}
            </Link>
          </p>
        </Card>
      </div>
    </div>
  );
}
