import { useState, useEffect } from 'react';
import FarmerLayout from '../../layouts/FarmerLayout';
import { batchService } from '../../services/batchService';
import TraceabilityTimeline from '../../components/batch/TraceabilityTimeline';
import { Select } from '../../components/common/Input';
import { PageLoader } from '../../components/common/Spinner';
import styles from './Traceability.module.css';

const Traceability = () => {
  const [batches, setBatches] = useState([]);
  const [selected, setSelected] = useState('');
  const [stages, setStages] = useState([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    batchService.getAll().then((data) => { setBatches(data); if (data[0]) setSelected(data[0].batchId); });
  }, []);

  useEffect(() => {
    if (!selected) return;
    setLoading(true);
    batchService.getTraceability(selected).then((data) => { setStages(data); setLoading(false); });
  }, [selected]);

  return (
    <FarmerLayout>
      <div className={styles.page}>
        <h1 className={styles.title}>Traceability</h1>
        <p className={styles.subtitle}>Track your batch journey from farm to buyer</p>
        <div className={styles.selector}>
          <Select label="Select Batch" value={selected} onChange={(e) => setSelected(e.target.value)}>
            {batches.map((b) => <option key={b.batchId} value={b.batchId}>{b.batchId} — {b.cropType}</option>)}
          </Select>
        </div>
        <div className={styles.card}>
          {loading ? <PageLoader text="Loading traceability..." /> : <TraceabilityTimeline stages={stages} />}
        </div>
      </div>
    </FarmerLayout>
  );
};

export default Traceability;
