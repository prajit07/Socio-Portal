import { useState, useRef, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { homeForRole } from '../lib/routes';
import { authApi, industriesApi } from '../api/client';
import { Button, Input, Select, Alert, Card } from '../components/ui';
import { Logo } from '../components/Navbar';
import DomainMultiSelect from '../components/DomainMultiSelect';
import InstitutionSelect from '../components/InstitutionSelect';
import { useTranslation } from 'react-i18next';

const INDUSTRY_TYPES = [
  { value: 'startup', label: 'Startup' },
  { value: 'msme', label: 'MSME' },
  { value: 'corporate', label: 'Corporate' },
  { value: 'csr', label: 'CSR Arm' },
  { value: 'research_institution', label: 'Research Institution' },
  { value: 'innovation_hub', label: 'Innovation Hub' },
  { value: 'ngo', label: 'NGO' },
];

const ROLE_OPTIONS = [
  { value: 'citizen', title: 'Citizen', desc: 'Report problems in your community.' },
  { value: 'student', title: 'Student', desc: 'Join via your institution (dept & roll no).' },
  { value: 'faculty', title: 'Faculty', desc: 'Mentor teams and review proposals at your institution.' },
  { value: 'university_admin', title: 'University', desc: 'Register your institution & mentor teams.' },
  { value: 'industry', title: 'Industry / Startup', desc: 'Discover & fund solutions.' },
  { value: 'government', title: 'Government', desc: 'Oversee impact & analytics.' },
];

// These accounts cannot log in until somebody approves them.
const WAITS_FOR_APPROVAL = ['government', 'university_admin', 'faculty'];

export default function Register() {
  const { t } = useTranslation();
  const { login } = useAuth();
  const navigate = useNavigate();
  const [role, setRole] = useState('citizen');
  const [form, setForm] = useState({ name: '', email: '', password: '', phone: '', company_name: '', industry_type: 'startup', domain_tags: [], university_id: '', university_label: '', department: '', roll_number: '' });
  const [step, setStep] = useState('form'); // 'form' | 'otp'
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [otp, setOtp] = useState('');
  const [devCode, setDevCode] = useState('');
  const [otpLoading, setOtpLoading] = useState(false);
  const [otpError, setOtpError] = useState('');
  const [emailExists, setEmailExists] = useState(false);
  const [resendIn, setResendIn] = useState(0);
  const submittingRef = useRef(false);

  useEffect(() => {
    if (resendIn <= 0) return;
    const t = setTimeout(() => setResendIn((s) => s - 1), 1000);
    return () => clearTimeout(t);
  }, [resendIn]);

  const hasInstitute = role === 'student' || role === 'faculty';

  const update = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const requestCode = async (email, purpose = 'register') => {
    if (resendIn > 0) return null;
    try {
      const res = await authApi.requestOtp(email, purpose);
      setDevCode(res.data.dev_code || '');
      setResendIn(30);
      return res.data;
    } catch {
      // non-fatal; user will still get the email if SMTP is configured
      return null;
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (role === 'faculty' && !form.university_id) {
      setError(t('Choose your institution from the list.'));
      return;
    }
    if (submittingRef.current) return; // guard against double-submit (second POST would 409)
    submittingRef.current = true;
    setError('');
    setEmailExists(false);
    setLoading(true);
    try {
      const payload = {
        name: form.name,
        email: form.email,
        password: form.password,
        role,
        phone: form.phone || undefined,
        university_id: hasInstitute && form.university_id ? form.university_id : undefined,
        department: hasInstitute ? form.department || undefined : undefined,
        roll_number: role === 'student' ? form.roll_number || undefined : undefined,
      };
      await authApi.register(payload);
      await requestCode(form.email, 'register');
      setStep('otp');
    } catch (err) {
      if (err.response?.status === 409) {
        setEmailExists(true);
      } else if (err.response) {
        const detail = err.response.data?.detail;
        setError(
          Array.isArray(detail)
            ? detail.map((d) => d.msg || JSON.stringify(d)).join(' ')
            : detail || t('Registration failed. Email may already be used.')
        );
      } else if (err.request) {
        // A response was never received: server asleep/restarting, DNS, offline
        // or a blocked CORS preflight. Only a real transport failure lands here.
        setError(t('Cannot reach the server. Is the backend running on :8000? Check the Network tab for a CORS/connection error.'));
      } else {
        // No response AND no request — the failure happened before the network
        // (a bug in this form), so don't blame the backend.
        console.error('Registration failed before dispatch:', err);
        setError(t('Something went wrong while submitting the form. Please try again.'));
      }
    } finally {
      setLoading(false);
      submittingRef.current = false;
    }
  };

  const handleVerify = async (e) => {
    e.preventDefault();
    setOtpError('');
    setOtpLoading(true);
    try {
      await authApi.verifyOtp(form.email, otp, 'register');
      if (WAITS_FOR_APPROVAL.includes(role)) {
        setStep('pending');
        return;
      }
      await login(form.email, form.password);
      if (role === 'industry' && form.company_name.trim() && form.domain_tags.length > 0) {
        try {
          await industriesApi.create({
            name: form.company_name.trim(),
            type: form.industry_type,
            domain_tags: form.domain_tags,
          });
        } catch {
          // profile creation is best-effort; user can finish it in Settings
        }
      }
      navigate(homeForRole(role));
    } catch (err) {
      setOtpError(err.response?.data?.detail || t('Invalid or expired code.'));
    } finally {
      setOtpLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-bg-soft flex flex-col">
      <div className="flex items-center justify-between px-6 h-[72px] border-b border-line bg-white">
        <Logo />
        <Link to="/login" className="text-sm font-semibold text-primary hover:text-primary-dark">
          {t('Sign In')}
        </Link>
      </div>

      <div className="flex flex-1 items-start justify-center px-4 py-12">
        <Card className="w-full max-w-xl">
          {step === 'pending' ? (
            <div className="text-center py-6">
              <h1 className="text-2xl font-extrabold text-primary-navy">{t('Waiting for approval')}</h1>
              <p className="mt-2 text-sm text-ink-soft">{t('Your email is verified. You can sign in once your account is approved.')}</p>
              <Link to="/" className="mt-6 inline-block"><Button>{t('Back to home')}</Button></Link>
            </div>
          ) : step === 'form' ? (
            <>
              <div className="mb-6">
                <h1 className="text-2xl font-extrabold text-primary-navy">{t('Create Account')}</h1>
                <p className="mt-1 text-sm text-ink-soft">{t('Join as the actor you represent.')}</p>
              </div>

              {error && <Alert variant="danger" className="mb-4">{error}</Alert>}
              {emailExists && (
                <Alert variant="warning" className="mb-4">
                  {t('This email is already registered.')}{' '}
                  <Link to="/login" className="font-semibold text-primary hover:underline">
                    {t('Sign In')}
                  </Link>
                </Alert>
              )}

              <form onSubmit={handleSubmit} className="space-y-5">
                <div>
                  <label className="block text-sm font-semibold text-ink mb-2">{t('I am a')}</label>
                  <div className="grid grid-cols-2 gap-3">
                    {ROLE_OPTIONS.map((r) => (
                      <button
                        type="button"
                        key={r.value}
                        onClick={() => setRole(r.value)}
                        className={`text-left rounded-card border p-4 transition-colors ${
                          role === r.value
                            ? 'border-primary bg-bg-soft ring-1 ring-primary'
                            : 'border-line hover:border-primary'
                        }`}
                      >
                        <div className={`font-bold text-sm ${role === r.value ? 'text-primary' : 'text-primary-navy'}`}>
                          {t(r.title)}
                        </div>
                        <div className="mt-1 text-xs text-ink-soft">{t(r.desc)}</div>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <Input
                    label={t("Full Name")}
                    required
                    value={form.name}
                    onChange={update('name')}
                    placeholder={t("John Doe")}
                  />
                  <Input
                    label={t("Email")}
                    type="email"
                    required
                    value={form.email}
                    onChange={update('email')}
                    placeholder={t("Enter your email")}
                  />
                  <Input 
                    label={t("Password")} 
                    type="password" 
                    name="password" 
                    value={form.password} 
                    onChange={update('password')}
                    hint={t("At least 8 characters.")} 
                    required 
                    minLength={8} 
                  />
                  <Input 
                    label={t("Phone (optional)")} 
                    name="phone" 
                    value={form.phone} 
                    onChange={update('phone')} 
                  />
                </div>
                
                {role === 'industry' && (
                  <div className="space-y-4">
                    <Input
                      label={t("Organisation Name")}
                      name="company_name"
                      value={form.company_name}
                      onChange={update('company_name')}
                      placeholder="e.g. Acme CleanTech"
                      required
                    />
                    <Select
                      label={t("Industry Type")}
                      name="industry_type"
                      value={form.industry_type}
                      onChange={update('industry_type')}
                      options={INDUSTRY_TYPES.map(it => ({ ...it, label: t(it.label) }))}
                    />
                    <div>
                      <label className="block text-sm font-semibold text-ink mb-2">
                        {t('Domain Expertise')}
                      </label>
                      <DomainMultiSelect
                        selected={form.domain_tags}
                        onChange={(tags) => setForm({ ...form, domain_tags: tags })}
                      />
                    </div>
                  </div>
                )}

                {hasInstitute && (
                  <div className="space-y-4">
                    <InstitutionSelect
                      value={form.university_id}
                      label={form.university_label}
                      onChange={(id, name) => setForm({ ...form, university_id: id || '', university_label: name || '' })}
                      error={undefined}
                    />
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <Input label={t("Department")} name="department" value={form.department} onChange={update('department')} placeholder={t("e.g. Computer Science")} required />
                      {role === 'student' && (
                        <Input label={t("Roll Number")} name="roll_number" value={form.roll_number} onChange={update('roll_number')} required />
                      )}
                    </div>
                  </div>
                )}

                <Button type="submit" size="lg" loading={loading} className="w-full">
                  {t('Create Account')}
                </Button>
              </form>

              <p className="mt-6 text-center text-sm text-ink-soft">
                {t('Already have an account?')} {' '}
                <Link to="/login" className="font-semibold text-primary hover:underline">
                  {t('Sign In')}
                </Link>
              </p>
            </>
          ) : (
            <>
              <div className="mb-6">
                <h1 className="text-2xl font-extrabold text-primary-navy">{t('Verify your email')}</h1>
                <p className="mt-1 text-sm text-ink-soft">
                  {t('We sent a 6-digit code to')} <span className="font-semibold text-ink">{form.email}</span>.
                </p>
              </div>

              {otpError && <Alert variant="danger" className="mb-4">{otpError}</Alert>}
              {devCode && (
                <Alert variant="info" className="mb-4 text-xs font-mono">
                  {t('DEV MODE: Use this code:')} <span className="font-bold text-primary">{devCode}</span>
                </Alert>
              )}

              <form onSubmit={handleVerify} className="space-y-4">
                <Input
                  label={t("Verification Code")}
                  name="otp"
                  value={otp}
                  onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                  placeholder={t("6-digit code")}
                  inputMode="numeric"
                  required
                />
                <Button type="submit" size="lg" loading={otpLoading} className="w-full">
                  {t('Verify & Sign In')}
                </Button>
              </form>

              <div className="mt-6 text-center text-sm">
                <span className="text-ink-soft">{t("Didn't receive a code?")} </span>
                <button
                  type="button"
                  className="font-semibold text-primary hover:underline disabled:opacity-50"
                  disabled={resendIn > 0}
                  onClick={async () => {
                    await requestCode(form.email, 'register');
                  }}
                >
                  {resendIn > 0 ? `Resend in ${resendIn}s` : t('Resend')}
                </button>
              </div>

              <div className="mt-4 text-center">
                <button type="button" className="text-ink-muted hover:underline" onClick={() => setStep('form')}>
                  Back
                </button>
              </div>
            </>
          )}
        </Card>
      </div>
    </div>
  );
}
