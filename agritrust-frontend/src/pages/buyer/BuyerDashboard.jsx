import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import BuyerLayout from '../../layouts/BuyerLayout';
import StatCard from '../../components/common/StatCard';
import { StatusBadge, GradeBadge } from '../../components/common/Badge';
import Button from '../../components/common/Button';
import { batchService } from '../../services/batchService';
import { paymentService } from '../../services/paymentService';
import { deliveryService } from '../../services/deliveryService';
import DeliveryMap from '../../components/maps/DeliveryMap';
import { ShoppingBag, Package, CreditCard, TrendingUp, ArrowRight } from 'lucide-react';
import styles from './BuyerDashboard.module.css';

const BuyerDashboard = () => {
  const { user } = useAuth();
  const [batches, setBatches] = useState([]);
  const [orders, setOrders] = useState([]);
  const [tracking, setTracking] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      batchService.getAll({ status: 'Available' }).catch(() => []),
      paymentService.getOrders().catch(() => []),
      deliveryService.listDeliveries().catch(() => []),
    ]).then(([b, o, d]) => {
      setBatches(b.slice(0, 4));
      setOrders(o.slice(0, 3));
      if (d.length > 0) {
        deliveryService.getTracking(d[0].orderId).then(setTracking).catch(() => null);
      }
      setLoading(false);
    });
  }, []);

  const totalSpent = orders.reduce((s, o) => s + o.totalAmount, 0);

  return (
    <BuyerLayout>
      <div className={styles.page}>
        <div className={styles.pageHead}>
          <div>
            <h1 className={styles.pageTitle}>Welcome, {user?.name?.split(' ')[0]} 👋</h1>
            <p className={styles.pageSubtitle}>Discover and purchase verified crop batches</p>
          </div>
          <Link to="/buyer/marketplace"><Button icon={<ShoppingBag size={16} />}>Browse Marketplace</Button></Link>
        </div>

        <div className={styles.statsGrid}>
          <StatCard title="Available Batches" value={loading ? '—' : batches.length} icon={<Package size={22} />} color="blue" />
          <StatCard title="My Orders" value={loading ? '—' : orders.length} icon={<ShoppingBag size={22} />} color="green" />
          <StatCard title="Total Spent" value={loading ? '—' : `₹${totalSpent.toLocaleString('en-IN')}`} icon={<CreditCard size={22} />} color="amber" />
          <StatCard title="Verified Batches" value={loading ? '—' : orders.length} icon={<TrendingUp size={22} />} color="green" />
        </div>

        <div className={styles.twoCol}>
          {/* Featured Batches */}
          <div className={styles.section}>
            <div className={styles.sectionHead}>
              <h2 className={styles.sectionTitle}>Available Batches</h2>
              <Link to="/buyer/marketplace"><Button variant="ghost" size="sm" icon={<ArrowRight size={14} />}>View All</Button></Link>
            </div>
            {loading ? (
              <div className={styles.skeletons}>{[1,2,3].map((i) => <div key={i} className={styles.skeleton} />)}</div>
            ) : (
              <div className={styles.batchList}>
                {batches.map((b) => (
                  <Link to={`/buyer/batch/${b.batchId}`} key={b.batchId} className={styles.batchRow}>
                    <div className={styles.batchImg}>
                      {b.imageUrl ? <img src={b.imageUrl} alt={b.cropType} /> : <span>🌾</span>}
                    </div>
                    <div className={styles.batchInfo}>
                      <p className={styles.batchName}>{b.cropType}</p>
                      <p className={styles.batchMeta}>{b.quantity} {b.unit} · {b.location}</p>
                    </div>
                    <GradeBadge grade={b.grade} />
                    <span className={styles.batchPrice}>₹{b.predictedPrice}/kg</span>
                    <ArrowRight size={14} className={styles.rowArrow} />
                  </Link>
                ))}
              </div>
            )}
          </div>

          {/* Recent Orders */}
          <div className={styles.section}>
            <div className={styles.sectionHead}>
              <h2 className={styles.sectionTitle}>Recent Orders</h2>
              <Link to="/buyer/orders"><Button variant="ghost" size="sm" icon={<ArrowRight size={14} />}>View All</Button></Link>
            </div>
            {loading ? (
              <div className={styles.skeletons}>{[1,2].map((i) => <div key={i} className={styles.skeleton} />)}</div>
            ) : orders.length === 0 ? (
              <div className={styles.empty}><ShoppingBag size={32} /><p>No orders yet</p></div>
            ) : (
              <div className={styles.orderList}>
                {orders.map((o) => (
                  <div key={o.orderId} className={styles.orderRow}>
                    <div className={styles.orderInfo}>
                      <p className={styles.orderId}>{o.orderId}</p>
                      <p className={styles.orderCrop}>{o.cropType} · {o.quantity} {o.unit}</p>
                    </div>
                    <div className={styles.orderRight}>
                      <p className={styles.orderAmount}>₹{o.totalAmount.toLocaleString('en-IN')}</p>
                      <StatusBadge status={o.status} />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {tracking && (
          <div className={styles.section}>
            <div className={styles.sectionHead}>
              <h2 className={styles.sectionTitle}>Live Delivery Tracking ({tracking.orderId})</h2>
              <StatusBadge status={tracking.deliveryStatus} />
            </div>
            <DeliveryMap
              pickup={tracking.pickup}
              destination={tracking.destination}
              actualGps={tracking.actualGps}
              estimatedRoute={tracking.estimatedRoute}
            />
          </div>
        )}
      </div>
    </BuyerLayout>
  );
};

export default BuyerDashboard;
