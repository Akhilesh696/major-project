import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  Leaf, LayoutDashboard, Users, Package,
  CreditCard, Activity, LogOut, Menu, X, ChevronRight
} from 'lucide-react';
import styles from './DashboardLayout.module.css';

const adminNav = [
  { to: '/admin/dashboard', icon: <LayoutDashboard size={18} />, label: 'Dashboard' },
  { to: '/admin/users', icon: <Users size={18} />, label: 'User Management' },
  { to: '/admin/batches', icon: <Package size={18} />, label: 'Batch Management' },
  { to: '/admin/transactions', icon: <CreditCard size={18} />, label: 'Transactions' },
  { to: '/admin/blockchain', icon: <Activity size={18} />, label: 'Blockchain Monitor' },
];

const AdminLayout = ({ children }) => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);

  const handleLogout = () => { logout(); navigate('/login'); };

  return (
    <div className={styles.layout}>
      <aside className={`${styles.sidebar} ${open ? styles.open : ''}`}>
        <div className={styles.sidebarTop}>
          <Link to="/admin/dashboard" className={styles.logo}>
            <Leaf size={20} /><span>AgriTrust</span>
          </Link>
          <button className={styles.closeBtn} onClick={() => setOpen(false)}><X size={20} /></button>
        </div>
        <div className={styles.roleTag} style={{ background: '#fef3c7', color: '#b45309' }}>Admin Portal</div>
        <nav className={styles.nav}>
          {adminNav.map((item) => (
            <Link
              key={item.to} to={item.to}
              className={`${styles.navItem} ${location.pathname === item.to ? styles.active : ''}`}
              onClick={() => setOpen(false)}
            >
              {item.icon}<span>{item.label}</span>
              {location.pathname === item.to && <ChevronRight size={14} className={styles.chevron} />}
            </Link>
          ))}
        </nav>
        <div className={styles.sidebarBottom}>
          <div className={styles.userInfo}>
            <div className={styles.avatar} style={{ background: '#f59e0b' }}>{user?.name?.[0]?.toUpperCase() || 'A'}</div>
            <div>
              <p className={styles.userName}>{user?.name || 'Admin'}</p>
              <p className={styles.userEmail}>{user?.email}</p>
            </div>
          </div>
          <button className={styles.logoutBtn} onClick={handleLogout}>
            <LogOut size={16} /><span>Logout</span>
          </button>
        </div>
      </aside>
      {open && <div className={styles.overlay} onClick={() => setOpen(false)} />}
      <div className={styles.main}>
        <header className={styles.header}>
          <button className={styles.menuBtn} onClick={() => setOpen(true)}><Menu size={22} /></button>
          <div className={styles.headerRight}>
            <div className={styles.headerUser}>
              <div className={styles.avatarSm} style={{ background: '#f59e0b' }}>{user?.name?.[0]?.toUpperCase() || 'A'}</div>
              <span>{user?.name}</span>
            </div>
          </div>
        </header>
        <main className={styles.content}>{children}</main>
      </div>
    </div>
  );
};

export default AdminLayout;
