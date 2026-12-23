import styles from './StatCard.module.css';

const StatCard = ({ title, value, icon, trend, color = 'green', subtitle }) => (
  <div className={`${styles.card} ${styles[color]}`}>
    <div className={styles.top}>
      <div>
        <p className={styles.title}>{title}</p>
        <p className={styles.value}>{value}</p>
        {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
      </div>
      <div className={`${styles.icon} ${styles[`icon_${color}`]}`}>{icon}</div>
    </div>
    {trend !== undefined && (
      <p className={`${styles.trend} ${trend >= 0 ? styles.up : styles.down}`}>
        {trend >= 0 ? '↑' : '↓'} {Math.abs(trend)}% from last month
      </p>
    )}
  </div>
);

export default StatCard;
