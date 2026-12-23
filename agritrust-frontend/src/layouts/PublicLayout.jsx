import { Link, useNavigate } from 'react-router-dom';
import { Leaf } from 'lucide-react';
import styles from './PublicLayout.module.css';

const PublicLayout = ({ children }) => {
  const navigate = useNavigate();
  return (
    <div className={styles.layout}>
      <nav className={styles.nav}>
        <div className={styles.navInner}>
          <Link to="/" className={styles.logo}>
            <Leaf size={22} />
            <span>AgriTrust</span>
          </Link>
          <div className={styles.navLinks}>
            <Link to="/marketplace" className={styles.navLink}>Marketplace</Link>
            <Link to="/verify" className={styles.navLink}>Verify Batch</Link>
            <Link to="/login" className={styles.navBtn}>Login</Link>
            <Link to="/register" className={`${styles.navBtn} ${styles.primary}`}>Register</Link>
          </div>
        </div>
      </nav>
      <main className={styles.main}>{children}</main>
      <footer className={styles.footer}>
        <div className={styles.footerInner}>
          <div className={styles.footerLogo}>
            <Leaf size={18} />
            <span>AgriTrust ML</span>
          </div>
          <p className={styles.footerText}>Decentralized Agricultural Supply Chain Platform</p>
          <p className={styles.footerCopy}>© 2026 AgriTrust. Powered by Blockchain + ML + IPFS</p>
        </div>
      </footer>
    </div>
  );
};

export default PublicLayout;
