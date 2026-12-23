import { useState, useEffect } from 'react';
import AdminLayout from '../../layouts/AdminLayout';
import StatCard from '../../components/common/StatCard';
import { StatusBadge, GradeBadge } from '../../components/common/Badge';
import { batchService } from '../../services/batchService';
import { deliveryService } from '../../services/deliveryService';
import api from '../../services/api';
import { Users, Package, CreditCard, Activity, TrendingUp, ShoppingCart } from 'lucide-react';
import styles from './AdminDashboard.module.css';

const AdminDashboard = () => {
  const [batches, setBatches]   = useState([]);
  const [deliveries, setDeliveries] = useState([]);
  const [stats, setStats]       = useState(null);
  const [loading, setLoading]   = useState(true);
  const [statsLoading, setStatsLoading] = useState(true);

  useEffect(() => {
    // Load live stats from backend
    api.get('/api/admin/stats')
      .then((res) => setStats(res.data))
      .catch(() => setStats(null))
      .finally(() => setStatsLoading(false));

    // Load recent batches
    batchService.getAll()
      .then((data) => { setBatches(Array.isArray(data) ? data.slice(0, 5) : []); })
      .catch(() => setBatches([]))
      .finally(() => setLoading(false));

    deliveryService.listDeliveries().then(setDeliveries).catch(() => setDeliveries([]));
  }, []);

  return (
    <AdminLayout>
      <div className={styles.page}>
        <div className={styles.pageHead}>
          <h1 className={styles.title}>Admin Dashboard</h1>
          <p className={styles.subtitle}>Live platform overview and monitoring</p>
        </div>

        <div className={styles.statsGrid}>
          <StatCard
            title="Total Batches"
            value={statsLoading ? '…' : (stats?.totalBatches ?? 0)}
            icon={<Package size={22} />} color="green" trend={12}
          />
          <StatCard
            title="Active Farmers"
            value={statsLoading ? '…' : (stats?.farmers ?? 0)}
            icon={<Users size={22} />} color="blue" trend={8}
          />
          <StatCard
            title="Active Buyers"
            value={statsLoading ? '…' : (stats?.buyers ?? 0)}
            icon={<Users size={22} />} color="amber" trend={15}
          />
          <StatCard
            title="Total Revenue"
            value={statsLoading ? '…' : `₹${((stats?.totalRevenue ?? 0) / 1000).toFixed(1)}K`}
            icon={<CreditCard size={22} />} color="green" trend={22}
          />
          <StatCard
            title="Blockchain TXs"
            value={statsLoading ? '…' : (stats?.blockchainTxCount ?? 0)}
            icon={<Activity size={22} />} color="blue"
          />
          <StatCard
            title="Completed Orders"
            value={statsLoading ? '…' : (stats?.completedOrders ?? 0)}
            icon={<TrendingUp size={22} />} color="green" trend={18}
          />
        </div>

        <div className={styles.section}>
          <h2 className={styles.sectionTitle}>Recent Batches</h2>
          <div className={styles.table}>
            <div className={styles.tableHead}>
              <span>Batch ID</span><span>Crop</span><span>Farmer</span>
              <span>Qty</span><span>Grade</span><span>Price</span><span>Status</span>
            </div>
            {loading ? (
              [1,2,3].map((i) => <div key={i} className={styles.skeleton} />)
            ) : batches.length === 0 ? (
              <div style={{ padding: '24px', textAlign: 'center', color: '#888' }}>
                No batches yet.
              </div>
            ) : (
              batches.map((b) => (
                <div key={b.batchId} className={styles.tableRow}>
                  <span className={styles.batchId}>{b.batchId}</span>
                  <span className={styles.crop}>{b.cropType}</span>
                  <span>{b.farmerName}</span>
                  <span>{b.quantity} {b.unit}</span>
                  <GradeBadge grade={b.grade} />
                  <span className={styles.price}>₹{b.predictedPrice}/kg</span>
                  <StatusBadge status={b.status} />
                </div>
              ))
            )}
          </div>
        </div>

        <div className={styles.section}>
          <h2 className={styles.sectionTitle}>Active Deliveries ({deliveries.length})</h2>
          <div className={styles.table}>
            <div className={styles.tableHead}>
              <span>Order ID</span><span>Batch</span><span>Pickup</span>
              <span>Destination</span><span>Distance</span><span>Cost</span><span>Status</span>
            </div>
            {deliveries.length === 0 ? (
              <div style={{ padding: '24px', textAlign: 'center', color: '#888' }}>No deliveries assigned yet.</div>
            ) : (
              deliveries.slice(0, 5).map((d) => (
                <div key={d.orderId} className={styles.tableRow}>
                  <span className={styles.batchId}>{d.orderId}</span>
                  <span>{d.batchId}</span>
                  <span>{d.pickupAddress}</span>
                  <span>{d.dropAddress}</span>
                  <span>{d.routeDistanceKm != null ? `${d.routeDistanceKm} km` : '—'}</span>
                  <span className={styles.price}>{d.estimatedCost != null ? `₹${d.estimatedCost}` : '—'}</span>
                  <StatusBadge status={d.deliveryStatus} />
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </AdminLayout>
  );
};

export default AdminDashboard;
