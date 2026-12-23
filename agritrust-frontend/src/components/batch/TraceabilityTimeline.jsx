import styles from './TraceabilityTimeline.module.css';

const icons = { Farmer: '🌾', Transport: '🚚', Buyer: '🛒' };

const TraceabilityTimeline = ({ stages }) => {
  if (!stages || stages.length === 0) return (
    <div className={styles.empty}>No traceability data available for this batch.</div>
  );

  return (
    <div className={styles.timeline}>
      {stages.map((stage, i) => (
        <div key={i} className={`${styles.item} ${stage.status === 'Completed' ? styles.done : stage.status === 'In Transit' ? styles.active : styles.pending}`}>
          <div className={styles.iconCol}>
            <div className={styles.icon}>{icons[stage.stage] || '📦'}</div>
            {i < stages.length - 1 && <div className={styles.line} />}
          </div>
          <div className={styles.content}>
            <div className={styles.stageHead}>
              <h3 className={styles.stageName}>{stage.stage}</h3>
              <span className={`${styles.stageBadge} ${styles[stage.status?.replace(' ', '')]}`}>{stage.status}</span>
            </div>
            <p className={styles.actor}>{stage.actor}</p>
            <p className={styles.location}>📍 {stage.location}</p>
            {stage.details && <p className={styles.details}>{stage.details}</p>}
            {stage.origin && stage.destination && (
              <p className={styles.route}>{stage.origin} → {stage.destination}</p>
            )}
            {stage.timestamp && (
              <p className={styles.time}>{new Date(stage.timestamp).toLocaleString('en-IN')}</p>
            )}
          </div>
        </div>
      ))}
    </div>
  );
};

export default TraceabilityTimeline;
