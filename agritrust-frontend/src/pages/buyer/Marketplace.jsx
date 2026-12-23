import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import BuyerLayout from '../../layouts/BuyerLayout';
import PublicLayout from '../../layouts/PublicLayout';
import { useAuth } from '../../context/AuthContext';
import { GradeBadge } from '../../components/common/Badge';
import Button from '../../components/common/Button';
import { batchService } from '../../services/batchService';
import { Search, SlidersHorizontal, ArrowRight, Package } from 'lucide-react';
import styles from './Marketplace.module.css';

const GRADES = ['All', 'A', 'B', 'C'];
const CROPS = ['All', 'Tomato', 'Potato', 'Onion', 'Rice', 'Wheat'];
const SORT_OPTIONS = [
  { value: 'newest', label: 'Newest First' },
  { value: 'price_asc', label: 'Price: Low to High' },
  { value: 'price_desc', label: 'Price: High to Low' },
  { value: 'grade', label: 'Best Grade' },
];

const Marketplace = ({ publicView = false }) => {
  const { user } = useAuth();
  const useBuyerLayout = !publicView && user?.role === 'buyer';
  const Layout = useBuyerLayout ? BuyerLayout : PublicLayout;
  const [batches, setBatches] = useState([]);
  const [filtered, setFiltered] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [grade, setGrade] = useState('All');
  const [crop, setCrop] = useState('All');
  const [sort, setSort] = useState('newest');

  useEffect(() => {
    batchService.getAll({ status: 'Available' }).then((data) => { setBatches(data); setLoading(false); });
  }, []);

  useEffect(() => {
    let result = [...batches];
    if (search) result = result.filter((b) => b.cropType.toLowerCase().includes(search.toLowerCase()) || b.location.toLowerCase().includes(search.toLowerCase()) || b.batchId.toLowerCase().includes(search.toLowerCase()));
    if (grade !== 'All') result = result.filter((b) => b.grade === grade);
    if (crop !== 'All') result = result.filter((b) => b.cropType === crop);
    if (sort === 'price_asc') result.sort((a, b) => a.predictedPrice - b.predictedPrice);
    else if (sort === 'price_desc') result.sort((a, b) => b.predictedPrice - a.predictedPrice);
    else if (sort === 'grade') result.sort((a, b) => a.grade.localeCompare(b.grade));
    else result.sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
    setFiltered(result);
  }, [search, grade, crop, sort, batches]);

  return (
    <Layout>
      <div className={styles.page}>
        <div className={styles.pageHead}>
          <div>
            <h1 className={styles.title}>Marketplace</h1>
            <p className={styles.subtitle}>{filtered.length} available batches</p>
          </div>
        </div>

        {/* Filters */}
        <div className={styles.filterBar}>
          <div className={styles.searchWrap}>
            <Search size={16} className={styles.searchIcon} />
            <input className={styles.searchInput} placeholder="Search crop, location, batch ID..." value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <div className={styles.filterGroup}>
            <SlidersHorizontal size={16} className={styles.filterIcon} />
            <div className={styles.tabs}>
              {GRADES.map((g) => <button key={g} className={`${styles.tab} ${grade === g ? styles.activeTab : ''}`} onClick={() => setGrade(g)}>Grade {g === 'All' ? 'All' : g}</button>)}
            </div>
          </div>
          <select className={styles.sortSelect} value={sort} onChange={(e) => setSort(e.target.value)}>
            {SORT_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </div>

        {/* Crop filter pills */}
        <div className={styles.cropPills}>
          {CROPS.map((c) => <button key={c} className={`${styles.pill} ${crop === c ? styles.activePill : ''}`} onClick={() => setCrop(c)}>{c}</button>)}
        </div>

        {loading ? (
          <div className={styles.grid}>{[1,2,3,4,5,6].map((i) => <div key={i} className={styles.skeleton} />)}</div>
        ) : filtered.length === 0 ? (
          <div className={styles.empty}><Package size={48} /><p>No batches match your filters</p><Button variant="outline" onClick={() => { setSearch(''); setGrade('All'); setCrop('All'); }}>Clear Filters</Button></div>
        ) : (
          <div className={styles.grid}>
            {filtered.map((b) => (
              <Link to={useBuyerLayout ? `/buyer/batch/${b.batchId}` : `/verify/${b.batchId}`} key={b.batchId} className={styles.card}>
                <div className={styles.cardImg}>
                  {b.imageUrl ? <img src={b.imageUrl} alt={b.cropType} /> : <span className={styles.emoji}>🌾</span>}
                  <div className={styles.cardImgOverlay}><GradeBadge grade={b.grade} /></div>
                </div>
                <div className={styles.cardBody}>
                  <div className={styles.cardTop}>
                    <span className={styles.batchId}>{b.batchId}</span>
                    <span className={styles.conf}>{b.confidence}% conf.</span>
                  </div>
                  <h3 className={styles.cropName}>{b.cropType}</h3>
                  <p className={styles.meta}>{b.quantity} {b.unit} · {b.location}</p>
                  <div className={styles.cardFooter}>
                    <span className={styles.price}>₹{b.predictedPrice}<small>/kg</small></span>
                    <span className={styles.buyBtn}>Buy Now <ArrowRight size={14} /></span>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </Layout>
  );
};

export default Marketplace;
