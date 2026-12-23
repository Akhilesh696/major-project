import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import PublicLayout from '../../layouts/PublicLayout';
import Button from '../../components/common/Button';
import Input, { Select } from '../../components/common/Input';
import { Leaf, User, Mail, Lock, MapPin, AlertCircle } from 'lucide-react';
import styles from './Auth.module.css';

const Register = () => {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [form, setForm] = useState({
    name: '', email: '', password: '', confirmPassword: '',
    role: params.get('role') || 'farmer', location: '',
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (form.password !== form.confirmPassword) { setError('Passwords do not match'); return; }
    if (form.password.length < 6) { setError('Password must be at least 6 characters'); return; }
    setLoading(true);
    try {
      const user = await register({
        name: form.name, email: form.email,
        password: form.password, role: form.role, location: form.location,
      });
      const map = {
        farmer:    '/farmer/dashboard',
        buyer:     '/buyer/dashboard',
        inspector: '/inspector/dashboard',
        admin:     '/admin/dashboard',
      };
      navigate(map[user.role] || '/');
    } catch (err) {
      setError(err.message || 'Registration failed');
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
            <h1 className={styles.title}>Create Account</h1>
            <p className={styles.subtitle}>Join the AgriTrust ML platform</p>
          </div>

          {error && (
            <div className={styles.errorBox}>
              <AlertCircle size={16} /><span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className={styles.form}>
            <Input label="Full Name" placeholder="Your full name" value={form.name} onChange={set('name')} icon={<User size={16} />} required />
            <Input label="Email Address" type="email" placeholder="you@example.com" value={form.email} onChange={set('email')} icon={<Mail size={16} />} required />

            <Select label="I am a" value={form.role} onChange={set('role')}>
              <option value="farmer">Farmer</option>
              <option value="buyer">Buyer</option>
            </Select>

            <Input label="Location / State" placeholder="e.g. Karnataka" value={form.location} onChange={set('location')} icon={<MapPin size={16} />} />
            <Input label="Password" type="password" placeholder="Min. 6 characters" value={form.password} onChange={set('password')} icon={<Lock size={16} />} required />
            <Input label="Confirm Password" type="password" placeholder="Repeat password" value={form.confirmPassword} onChange={set('confirmPassword')} icon={<Lock size={16} />} required />
            <Button type="submit" fullWidth loading={loading} size="lg">Create Account</Button>
          </form>

          <p className={styles.switchText}>
            Already have an account? <Link to="/login" className={styles.link}>Sign in</Link>
          </p>
        </div>
      </div>
    </PublicLayout>
  );
};

export default Register;
