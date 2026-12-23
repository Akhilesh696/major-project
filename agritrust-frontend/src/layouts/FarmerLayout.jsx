import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  Leaf, LayoutDashboard, PlusCircle, Package, QrCode,
  LogOut, Menu, X, ChevronRight, User, ArrowLeftRight
} from 'lucide-react';
import styles from './DashboardLayout.module.css';

const farmerNav = [
  { to: '/farmer/dashboard', icon: <LayoutDashboard size={18} />, label: 'Dashboard' },
  { to: '/farmer/create-batch', icon: <PlusCircle size={18} />, label: 'Create Batch' },
  { to: '/farmer/batches', icon: <Package size={18} />, label: 'My Batches' },
  { to: '/farmer/traceability', icon: <ArrowLeftRight size={18} />, label: 'Traceability' },
];

const FarmerLayout = ({ children }) => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);

  const handleLogout = () => { logout(); navigate('/login'); };

  return (
    <div className={styles.layout}>
      {/* Sidebar */}
      <aside className={`${styles.sidebar} ${open ? styles.open : ''}`}>
        <div className={styles.sidebarTop}>
          <Link to="/farmer/dashboard" className={styles.logo}>
            <Leaf size={20} />
            <span>AgriTrust</span>
          </Link>
          <button className={styles.closeBtn} onClick={() => setOpen(false)}><X size={20} /></button>
        </div>
        <div className={styles.roleTag}>Farmer Portal</div>
        <nav className={styles.nav}>
          {farmerNav.map((item) => (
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
            <div className={styles.avatar}>{user?.name?.[0]?.toUpperCase() || 'F'}</div>
            <div>
              <p className={styles.userName}>{user?.name || 'Farmer'}</p>
              <p className={styles.userEmail}>{user?.email}</p>
            </div>
          </div>
          <button className={styles.logoutBtn} onClick={handleLogout}>
            <LogOut size={16} /><span>Logout</span>
          </button>
        </div>
      </aside>

      {open && <div className={styles.overlay} onClick={() => setOpen(false)} />}

      {/* Main */}
      <div className={styles.main}>
        <header className={styles.header}>
          <button className={styles.menuBtn} onClick={() => setOpen(true)}><Menu size={22} /></button>
          <div className={styles.headerRight}>
            <div className={styles.headerUser}>
              <div className={styles.avatarSm}>{user?.name?.[0]?.toUpperCase() || 'F'}</div>
              <span>{user?.name}</span>
            </div>
          </div>
        </header>
        <main className={styles.content}>{children}</main>
      </div>
    </div>
  );
};

export default FarmerLayout;
