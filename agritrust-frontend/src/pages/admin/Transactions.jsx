import { useState, useEffect } from 'react';
import AdminLayout from '../../layouts/AdminLayout';
import { StatusBadge } from '../../components/common/Badge';
import api from '../../services/api';
import { RefreshCw } from 'lucide-react';
import styles from './Transactions.module.css';

const Transactions = () => {
  const [orders, setOrders]   = useState([]);
  const [loading, setLoading] = useState(true);

  const fetchOrders = () => {
    setLoading(true);
    api.get('/api/admin/orders')
      .then((res) => setOrders(res.data))
      .catch(() => setOrders([]))
      .finally(() => setLoading(false));
  };

  useEffect(() => { fetchOrders(); }, []);

  return (
    <AdminLayout>
      <div className={styles.page}>
        <div style={{ display:'flex', justifyContent:'space-between', alignItems:'center', marginBottom:16 }}>
          <div>
            <h1 className={styles.title}>Payment Transactions</h1>
            <p className={styles.subtitle}>{orders.length} transactions (live)</p>
          </div>
          <button onClick={fetchOrders} style={{ display:'flex', alignItems:'center', gap:6, padding:'8px 16px', borderRadius:8, border:'1px solid #ddd', background:'#fff', cursor:'pointer' }}>
            <RefreshCw size={14} /> Refresh
          </button>
        </div>
        <div className={styles.table}>
          <div className={styles.tableHead}>
            <span>Order ID</span><span>Batch</span><span>Buyer</span>
            <span>Farmer</span><span>Crop</span><span>Amount</span>
            <span>Date</span><span>Status</span>
          </div>
          {loading ? (
            [1,2,3].map((i) => (
              <div key={i} style={{ height:40, background:'#f0f0f0', margin:'4px 0', borderRadius:6 }} />
            ))
          ) : orders.length === 0 ? (
            <div style={{ padding:32, textAlign:'center', color:'#888' }}>No transactions yet.</div>
          ) : (
            orders.map((o) => (
              <div key={o.orderId} className={styles.tableRow}>
                <span className={styles.id}>{o.orderId}</span>
                <span className={styles.id}>{o.batchId}</span>
                <span>{o.buyerEmail}</span>
                <span>{o.farmerEmail || '—'}</span>
                <span>{o.cropType}</span>
                <span className={styles.amount}>₹{Number(o.totalAmount).toLocaleString('en-IN')}</span>
                <span className={styles.date}>
                  {o.createdAt ? new Date(o.createdAt).toLocaleDateString('en-IN') : '—'}
                </span>
                <StatusBadge status={o.status} />
              </div>
            ))
          )}
        </div>
      </div>
    </AdminLayout>
  );
};

export default Transactions;

