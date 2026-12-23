import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  Leaf, LayoutDashboard, ShoppingBag, History,
  QrCode, LogOut, Menu, X, ChevronRight, ArrowLeftRight
} from 'lucide-react';
import styles from './DashboardLayout.module.css';

const buyerNav = [
  { to: '/buyer/dashboard', icon: <LayoutDashboard size={18} />, label: 'Dashboard' },
  { to: '/buyer/marketplace', icon: <ShoppingBag size={18} />, label: 'Marketplace' },
  { to: '/buyer/orders', icon: <History size={18} />, label: 'Purchase History' },
  { to: '/buyer/verify', icon: <QrCode size={18} />, label: 'Verify Batch' },
  { to: '/buyer/traceability', icon: <ArrowLeftRight size={18} />, label: 'Traceability' },
];

const BuyerLayout = ({ children }) => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);

  const handleLogout = () => { logout(); navigate('/login'); };

  return (
    <div className={styles.layout}>
      <aside className={`${styles.sidebar} ${open ? styles.open : ''}`}>
        <div className={styles.sidebarTop}>
          <Link to="/buyer/dashboard" className={styles.logo}>
            <Leaf size={20} /><span>AgriTrust</span>
          </Link>
          <button className={styles.closeBtn} onClick={() => setOpen(false)}><X size={20} /></button>
        </div>
        <div className={styles.roleTag} style={{ background: '#e0f2fe', color: '#0369a1' }}>Buyer Portal</div>
        <nav className={styles.nav}>
          {buyerNav.map((item) => (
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
            <div className={styles.avatar} style={{ background: '#0ea5e9' }}>{user?.name?.[0]?.toUpperCase() || 'B'}</div>
            <div>
              <p className={styles.userName}>{user?.name || 'Buyer'}</p>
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
              <div className={styles.avatarSm} style={{ background: '#0ea5e9' }}>{user?.name?.[0]?.toUpperCase() || 'B'}</div>
              <span>{user?.name}</span>
            </div>
          </div>
        </header>
        <main className={styles.content}>{children}</main>
      </div>
    </div>
  );
};

export default BuyerLayout;
