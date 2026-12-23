import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import PublicLayout from '../../layouts/PublicLayout';
import Button from '../../components/common/Button';
import Input from '../../components/common/Input';
import { Leaf, Mail, Lock, KeyRound, AlertCircle, CheckCircle, ArrowLeft } from 'lucide-react';
import api from '../../services/api';
import styles from './Auth.module.css';
import fpStyles from './ForgotPassword.module.css';

const ForgotPassword = () => {
  const navigate = useNavigate();
  const [step, setStep] = useState('email');
  const [email, setEmail] = useState('');
  const [otp, setOtp] = useState('');
  const [serverOtp, setServerOtp] = useState('');   // OTP returned by backend (demo mode)
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  // ── Step 1: Send OTP ───────────────────────────────────────────────────────
  const handleSendOtp = async (e) => {
    e.preventDefault();
    setError('');
    const trimmedEmail = email.trim().toLowerCase();
    if (!trimmedEmail) { setError('Please enter your email address'); return; }

    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(trimmedEmail)) { setError('Please enter a valid email address'); return; }

    setLoading(true);
    try {
      const res = await api.post('/api/auth/forgot-password', { email: trimmedEmail });
      // Backend returns OTP in demo mode so we can display it
      setServerOtp(res.data.otp || '');
      setStep('otp');
    } catch (err) {
      const msg = err.response?.data?.detail || 'Failed to send OTP. Please try again.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  // ── Step 2: Verify OTP ─────────────────────────────────────────────────────
  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    setError('');
    if (!otp.trim()) { setError('Please enter the OTP'); return; }
    // Client-side check against server-returned OTP (demo mode)
    if (otp.trim() !== serverOtp) {
      setError('Invalid OTP. Please check and try again.');
      return;
    }
    setStep('reset');
  };

  // ── Step 3: Reset Password ─────────────────────────────────────────────────
  const handleResetPassword = async (e) => {
    e.preventDefault();
    setError('');
    if (password.length < 6) { setError('Password must be at least 6 characters'); return; }
    if (password !== confirmPassword) { setError('Passwords do not match'); return; }

    setLoading(true);
    try {
      await api.post('/api/auth/reset-password', {
        email: email.trim().toLowerCase(),
        otp: serverOtp,
        new_password: password,
      });
      setStep('done');
    } catch (err) {
      const msg = err.response?.data?.detail || 'Failed to reset password. Please try again.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <PublicLayout>
      <div className={styles.page}>
        <div className={styles.card}>

          {/* ── Email Step ── */}
          {step === 'email' && (
            <>
              <div className={styles.logoWrap}>
                <div className={styles.logoIcon}><KeyRound size={24} /></div>
                <h1 className={styles.title}>Forgot Password?</h1>
                <p className={styles.subtitle}>Enter your registered email and we'll send you an OTP to reset your password</p>
              </div>
              {error && <div className={styles.errorBox}><AlertCircle size={16} /><span>{error}</span></div>}
              <form onSubmit={handleSendOtp} className={styles.form}>
                <Input
                  label="Registered Email"
                  type="email"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  icon={<Mail size={16} />}
                  required
                />
                <Button type="submit" fullWidth loading={loading} size="lg">
                  Send OTP
                </Button>
              </form>
              <p className={styles.switchText}>
                <Link to="/login" className={styles.backLink}>
                  <ArrowLeft size={14} /> Back to Login
                </Link>
              </p>
            </>
          )}

          {/* ── OTP Step ── */}
          {step === 'otp' && (
            <>
              <div className={styles.logoWrap}>
                <div className={`${styles.logoIcon} ${fpStyles.otpIcon}`}><Mail size={24} /></div>
                <h1 className={styles.title}>Check Your Email</h1>
                <p className={styles.subtitle}>
                  We sent a 6-digit OTP to <strong>{email}</strong>
                </p>
              </div>
              {serverOtp && (
                <div className={fpStyles.demoBanner}>
                  <span>🔑 Demo OTP:</span>
                  <strong className={fpStyles.otpCode}>{serverOtp}</strong>
                  <span className={fpStyles.demoNote}>(shown here since email is in demo mode)</span>
                </div>
              )}
              {error && <div className={styles.errorBox}><AlertCircle size={16} /><span>{error}</span></div>}
              <form onSubmit={handleVerifyOtp} className={styles.form}>
                <Input
                  label="Enter OTP"
                  type="text"
                  placeholder="6-digit code"
                  value={otp}
                  onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                  icon={<KeyRound size={16} />}
                  maxLength={6}
                  required
                />
                <Button type="submit" fullWidth loading={loading} size="lg">
                  Verify OTP
                </Button>
              </form>
              <p className={styles.switchText}>
                Didn't receive it?{' '}
                <button className={fpStyles.resendBtn} onClick={() => { setStep('email'); setOtp(''); setError(''); }}>
                  Resend OTP
                </button>
              </p>
            </>
          )}

          {/* ── Reset Password Step ── */}
          {step === 'reset' && (
            <>
              <div className={styles.logoWrap}>
                <div className={`${styles.logoIcon} ${fpStyles.resetIcon}`}><Lock size={24} /></div>
                <h1 className={styles.title}>Set New Password</h1>
                <p className={styles.subtitle}>Choose a strong password for your account</p>
              </div>
              {error && <div className={styles.errorBox}><AlertCircle size={16} /><span>{error}</span></div>}
              <form onSubmit={handleResetPassword} className={styles.form}>
                <Input
                  label="New Password"
                  type="password"
                  placeholder="Min. 6 characters"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  icon={<Lock size={16} />}
                  required
                />
                <Input
                  label="Confirm New Password"
                  type="password"
                  placeholder="Repeat new password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  icon={<Lock size={16} />}
                  required
                />
                <Button type="submit" fullWidth loading={loading} size="lg">
                  Reset Password
                </Button>
              </form>
            </>
          )}

          {/* ── Success Step ── */}
          {step === 'done' && (
            <div className={fpStyles.successWrap}>
              <div className={fpStyles.successIcon}><CheckCircle size={56} /></div>
              <h1 className={styles.title}>Password Reset!</h1>
              <p className={styles.subtitle}>
                Your password has been successfully updated. You can now log in with your new password.
              </p>
              <Button fullWidth size="lg" onClick={() => navigate('/login')}>
                Back to Login
              </Button>
            </div>
          )}

        </div>
      </div>
    </PublicLayout>
  );
};

export default ForgotPassword;
