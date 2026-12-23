import styles from './Badge.module.css';

const Badge = ({ children, variant = 'default', size = 'md' }) => (
  <span className={`${styles.badge} ${styles[variant]} ${styles[size]}`}>{children}</span>
);

export const GradeBadge = ({ grade }) => (
  <Badge variant={`grade${grade}`} size="md">{grade} Grade</Badge>
);

export const StatusBadge = ({ status }) => {
  const map = { Available: 'available', Processing: 'processing', Purchased: 'purchased', Completed: 'completed' };
  return <Badge variant={map[status] || 'default'}>{status}</Badge>;
};

export default Badge;
