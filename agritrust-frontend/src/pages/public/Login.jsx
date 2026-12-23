import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import PublicLayout from '../../layouts/PublicLayout';
import Button from '../../components/common/Button';
import Input from '../../components/common/Input';
import { Leaf, Mail, Lock, AlertCircle } from 'lucide-react';
import styles from './Auth.module.css';

const Login = () => {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: '', password: '' });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const user = await login(form.email, form.password);
      const map = {
        farmer: '/farmer/dashboard',
        buyer: '/buyer/dashboard',
        transporter: '/transporter/dashboard',
        inspector: '/inspector/dashboard',
        admin: '/admin/dashboard',
      };
      navigate(map[user.role] || '/');
    } catch (err) {
      setError(err.message || 'Login failed. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const demoLogin = async (role) => {
    const creds = { farmer: 'ravi@farm.com', buyer: 'arjun@buyer.com', admin: 'admin@agritrust.com' };
    setForm({ email: creds[role], password: 'password123' });
    setError('');
    setLoading(true);
    try {
      const user = await login(creds[role], 'password123');
      const map = { farmer: '/farmer/dashboard', buyer: '/buyer/dashboard', admin: '/admin/dashboard' };
      navigate(map[user.role] || '/');
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <PublicLayout>
      <div className={styles.page}>
        <div className={styles.card}>
          <div className={styles.logoWrap}>
            <div className={styles.logoIcon}><Leaf size={24} /></div>
            <h1 className={styles.title}>Welcome Back</h1>
            <p className={styles.subtitle}>Sign in to your AgriTrust account</p>
          </div>

          {error && (
            <div className={styles.errorBox}>
              <AlertCircle size={16} />
              <span>{error}</span>
              <Link to="/forgot-password" className={styles.errorForgot}>Reset password?</Link>
            </div>
          )}

          <form onSubmit={handleSubmit} className={styles.form}>
            <Input
              label="Email Address"
              type="email"
              placeholder="you@example.com"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              icon={<Mail size={16} />}
              required
            />
            <Input
              label="Password"
              type="password"
              placeholder="Enter your password"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              icon={<Lock size={16} />}
              required
            />
            <div className={styles.forgotRow}>
              <Link to="/forgot-password" className={styles.forgotLink}>Forgot password?</Link>
            </div>
            <Button type="submit" fullWidth loading={loading} size="lg">Sign In</Button>
          </form>

          <div className={styles.divider}><span>or try a demo account</span></div>
          <div className={styles.demoGrid}>
            <button className={`${styles.demoBtn} ${styles.farmer}`} onClick={() => demoLogin('farmer')}>🌾 Farmer</button>
            <button className={`${styles.demoBtn} ${styles.buyer}`} onClick={() => demoLogin('buyer')}>🛒 Buyer</button>
            <button className={`${styles.demoBtn} ${styles.admin}`} onClick={() => demoLogin('admin')}>⚙️ Admin</button>
          </div>

          <p className={styles.switchText}>
            Don't have an account? <Link to="/register" className={styles.link}>Register here</Link>
          </p>
        </div>
      </div>
    </PublicLayout>
  );
};

export default Login;
