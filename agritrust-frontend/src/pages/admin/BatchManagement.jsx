import { useState, useEffect } from 'react';
import AdminLayout from '../../layouts/AdminLayout';
import { GradeBadge, StatusBadge } from '../../components/common/Badge';
import { batchService } from '../../services/batchService';
import { Search, Package } from 'lucide-react';
import styles from './BatchManagement.module.css';

const BatchManagement = () => {
  const [batches, setBatches] = useState([]);
  const [filtered, setFiltered] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');

  useEffect(() => {
    batchService.getAll().then((data) => { setBatches(data); setFiltered(data); setLoading(false); });
  }, []);

  useEffect(() => {
    let result = batches;
    if (search) result = result.filter((b) => b.cropType.toLowerCase().includes(search.toLowerCase()) || b.batchId.toLowerCase().includes(search.toLowerCase()) || b.farmerName?.toLowerCase().includes(search.toLowerCase()));
    if (statusFilter !== 'All') result = result.filter((b) => b.status === statusFilter);
    setFiltered(result);
  }, [search, statusFilter, batches]);

  return (
    <AdminLayout>
      <div className={styles.page}>
        <div className={styles.pageHead}>
          <div>
            <h1 className={styles.title}>Batch Management</h1>
            <p className={styles.subtitle}>{batches.length} total batches</p>
          </div>
        </div>

        <div className={styles.filters}>
          <div className={styles.searchWrap}>
            <Search size={16} className={styles.searchIcon} />
            <input className={styles.searchInput} placeholder="Search batches..." value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <div className={styles.tabs}>
            {['All', 'Available', 'Processing', 'Purchased', 'Completed'].map((s) => (
              <button key={s} className={`${styles.tab} ${statusFilter === s ? styles.activeTab : ''}`} onClick={() => setStatusFilter(s)}>{s}</button>
            ))}
          </div>
        </div>

        <div className={styles.table}>
          <div className={styles.tableHead}>
            <span>Batch ID</span><span>Crop</span><span>Farmer</span><span>Qty</span><span>Location</span><span>Grade</span><span>Price</span><span>Status</span>
          </div>
          {loading ? (
            [1,2,3,4].map((i) => <div key={i} className={styles.skeleton} />)
          ) : filtered.length === 0 ? (
            <div className={styles.empty}><Package size={32} /><p>No batches found</p></div>
          ) : (
            filtered.map((b) => (
              <div key={b.batchId} className={styles.tableRow}>
                <span className={styles.batchId}>{b.batchId}</span>
                <span className={styles.crop}>{b.cropType}</span>
                <span>{b.farmerName}</span>
                <span>{b.quantity} {b.unit}</span>
                <span>{b.location}</span>
                <GradeBadge grade={b.grade} />
                <span className={styles.price}>₹{b.predictedPrice}/kg</span>
                <StatusBadge status={b.status} />
              </div>
            ))
          )}
        </div>
      </div>
    </AdminLayout>
  );
};

export default BatchManagement;
