import styles from './Spinner.module.css';

const Spinner = ({ size = 'md', text = '' }) => (
  <div className={styles.wrap}>
    <div className={`${styles.spinner} ${styles[size]}`} />
    {text && <p className={styles.text}>{text}</p>}
  </div>
);

export const PageLoader = ({ text = 'Loading...' }) => (
  <div className={styles.page}>
    <div className={styles.spinnerLg} />
    <p className={styles.pageText}>{text}</p>
  </div>
);

export default Spinner;
