import styles from './Input.module.css';

const Input = ({ label, error, hint, icon, className = '', ...props }) => (
  <div className={`${styles.group} ${className}`}>
    {label && <label className={styles.label}>{label}</label>}
    <div className={styles.inputWrap}>
      {icon && <span className={styles.icon}>{icon}</span>}
      <input className={`${styles.input} ${icon ? styles.withIcon : ''} ${error ? styles.hasError : ''}`} {...props} />
    </div>
    {error && <p className={styles.error}>{error}</p>}
    {hint && !error && <p className={styles.hint}>{hint}</p>}
  </div>
);

export const Select = ({ label, error, children, className = '', ...props }) => (
  <div className={`${styles.group} ${className}`}>
    {label && <label className={styles.label}>{label}</label>}
    <select className={`${styles.input} ${error ? styles.hasError : ''}`} {...props}>{children}</select>
    {error && <p className={styles.error}>{error}</p>}
  </div>
);

export const Textarea = ({ label, error, className = '', ...props }) => (
  <div className={`${styles.group} ${className}`}>
    {label && <label className={styles.label}>{label}</label>}
    <textarea className={`${styles.input} ${styles.textarea} ${error ? styles.hasError : ''}`} {...props} />
    {error && <p className={styles.error}>{error}</p>}
  </div>
);

export default Input;
