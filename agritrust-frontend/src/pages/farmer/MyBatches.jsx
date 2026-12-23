import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import FarmerLayout from '../../layouts/FarmerLayout';
import { StatusBadge, GradeBadge } from '../../components/common/Badge';
import Button from '../../components/common/Button';
import Input from '../../components/common/Input';
import { batchService } from '../../services/batchService';
import { Package, Search, ArrowRight, PlusCircle } from 'lucide-react';
import styles from './MyBatches.module.css';

const MyBatches = () => {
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
    if (search) result = result.filter((b) => b.cropType.toLowerCase().includes(search.toLowerCase()) || b.batchId.toLowerCase().includes(search.toLowerCase()));
    if (statusFilter !== 'All') result = result.filter((b) => b.status === statusFilter);
    setFiltered(result);
  }, [search, statusFilter, batches]);

  const statuses = ['All', 'Available', 'Processing', 'Purchased', 'Completed'];

  return (
    <FarmerLayout>
      <div className={styles.page}>
        <div className={styles.pageHead}>
          <div>
            <h1 className={styles.title}>My Batches</h1>
            <p className={styles.subtitle}>{batches.length} total batches</p>
          </div>
          <Link to="/farmer/create-batch"><Button icon={<PlusCircle size={16} />}>New Batch</Button></Link>
        </div>

        <div className={styles.filters}>
          <div className={styles.searchWrap}>
            <Search size={16} className={styles.searchIcon} />
            <input className={styles.searchInput} placeholder="Search by crop or batch ID..." value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <div className={styles.statusTabs}>
            {statuses.map((s) => (
              <button key={s} className={`${styles.tab} ${statusFilter === s ? styles.activeTab : ''}`} onClick={() => setStatusFilter(s)}>{s}</button>
            ))}
          </div>
        </div>

        {loading ? (
          <div className={styles.grid}>{[1,2,3,4].map((i) => <div key={i} className={styles.skeleton} />)}</div>
        ) : filtered.length === 0 ? (
          <div className={styles.empty}>
            <Package size={48} />
            <p>No batches found</p>
            <Link to="/farmer/create-batch"><Button size="sm">Create First Batch</Button></Link>
          </div>
        ) : (
          <div className={styles.grid}>
            {filtered.map((b) => (
              <Link to={`/farmer/batch/${b.batchId}`} key={b.batchId} className={styles.card}>
                <div className={styles.cardImg}>
                  {b.imageUrl
                    ? <img src={b.imageUrl.startsWith('http') ? b.imageUrl : `${import.meta.env.VITE_API_URL || 'http://localhost:8000'}${b.imageUrl}`} alt={b.cropType} />
                    : <span className={styles.emoji}>🌾</span>}
                </div>
                <div className={styles.cardBody}>
                  <div className={styles.cardTop}>
                    <span className={styles.batchId}>{b.batchId}</span>
                    <StatusBadge status={b.status} />
                  </div>
                  <h3 className={styles.cropName}>{b.cropType}</h3>
                  <p className={styles.meta}>{b.quantity} {b.unit} · {b.location}</p>
                  <div className={styles.cardBottom}>
                    {b.grade ? <GradeBadge grade={b.grade} /> : <span className={styles.pendingGrade}>Grade Pending</span>}
                    <span className={styles.price}>{b.predictedPrice != null ? `₹${b.predictedPrice}/kg` : '—'}</span>
                  </div>
                  <p className={styles.date}>{new Date(b.harvestDate).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}</p>
                </div>
                <div className={styles.cardArrow}><ArrowRight size={16} /></div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </FarmerLayout>
  );
};

export default MyBatches;
