import styles from './Card.module.css';

const Card = ({ children, className = '', padding = true, hover = false, onClick }) => (
  <div
    className={`${styles.card} ${padding ? styles.padded : ''} ${hover ? styles.hover : ''} ${className}`}
    onClick={onClick}
    style={onClick ? { cursor: 'pointer' } : {}}
  >
    {children}
  </div>
);

export const CardHeader = ({ title, subtitle, action, icon }) => (
  <div className={styles.header}>
    <div className={styles.headerLeft}>
      {icon && <span className={styles.headerIcon}>{icon}</span>}
      <div>
        <h3 className={styles.title}>{title}</h3>
        {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
      </div>
    </div>
    {action && <div>{action}</div>}
  </div>
);

export default Card;
