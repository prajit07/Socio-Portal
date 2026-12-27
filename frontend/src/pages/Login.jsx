import { useState, useRef, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { homeForRole } from '../lib/routes';
import { Button, Input, Alert, Card } from '../components/ui';
import { useTranslation } from 'react-i18next';

export default function Login() {
  const { t } = useTranslation();
  const { login, user } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [notRegistered, setNotRegistered] = useState(false);
  const [loading, setLoading] = useState(false);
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
      if (err.response?.status === 404) {
        setNotRegistered(true);
      } else if (err.response) {
        setError(err.response.data?.detail || t('Invalid email or password.'));
      } else {
        setError(t('Cannot reach the server. Is the backend running on :8000? Check the Network tab for a CORS/connection error.'));
      }
    } finally {
      setLoading(false);
      submittingRef.current = false;
    }
  };

  return (
    <div className="min-h-screen bg-bg-soft flex flex-col">
      <div className="flex items-center justify-between px-6 h-[72px] border-b border-line bg-white">
        <Link to="/" className="flex items-center gap-2">
          <span className="flex h-9 w-9 items-center justify-center rounded-btn bg-primary text-white">
            <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 2l3 7h7l-5.5 4.5L18 21l-6-4-6 4 1.5-7.5L2 9h7z" />
            </svg>
          </span>
          <span className="text-lg font-extrabold text-primary-navy">Socio Connect</span>
        </Link>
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
