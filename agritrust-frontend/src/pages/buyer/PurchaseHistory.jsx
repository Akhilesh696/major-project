import { useState, useEffect } from 'react';
import BuyerLayout from '../../layouts/BuyerLayout';
import { StatusBadge } from '../../components/common/Badge';
import { paymentService } from '../../services/paymentService';
import { ShoppingBag } from 'lucide-react';
import styles from './PurchaseHistory.module.css';

const PurchaseHistory = () => {
  const [orders, setOrders] = useState([]);
  const [payments, setPayments] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      paymentService.getOrders().catch(() => []),
      paymentService.getPaymentHistory().catch(() => []),
    ])
      .then(([ord, pmt]) => {
        setOrders(Array.isArray(ord) ? ord : []);
        setPayments(Array.isArray(pmt) ? pmt : []);
      })
      .finally(() => setLoading(false));
  }, []);

  return (
    <BuyerLayout>
      <div className={styles.page}>
        <h1 className={styles.title}>Purchase History</h1>
        <p className={styles.subtitle}>{orders.length} orders</p>

        {loading ? (
          <div className={styles.skeletons}>{[1,2,3].map((i) => <div key={i} className={styles.skeleton} />)}</div>
        ) : orders.length === 0 ? (
          <div className={styles.empty}><ShoppingBag size={48} /><p>No purchases yet</p></div>
        ) : (
          <div className={styles.table}>
            <div className={styles.tableHead}>
              <span>Order ID</span><span>Batch</span><span>Crop</span><span>Qty</span><span>Amount</span><span>Date</span><span>Status</span>
            </div>
            {orders.map((o) => (
              <div key={o.orderId} className={styles.tableRow}>
                <span className={styles.orderId}>{o.orderId}</span>
                <span className={styles.batchId}>{o.batchId}</span>
                <span className={styles.crop}>{o.cropType}</span>
                <span>{o.quantity} {o.unit}</span>
                <span className={styles.amount}>₹{(o.totalAmount ?? 0).toLocaleString('en-IN')}</span>
                <span className={styles.date}>{new Date(o.createdAt ?? o.timestamp).toLocaleDateString('en-IN')}</span>
                <StatusBadge status={o.status} />
              </div>
            ))}
          </div>
        )}

        {payments.length > 0 && (
          <div style={{ marginTop: '2rem' }}>
            <h2 className={styles.title} style={{ fontSize: '1.15rem' }}>Razorpay Payment History</h2>
            <div className={styles.table}>
              <div className={styles.tableHead}>
                <span>Order ID</span><span>Payment ID</span><span>Method</span><span>Amount</span><span>Mode</span><span>Refund</span><span>Status</span>
              </div>
              {payments.map((p) => (
                <div key={p.razorpayOrderId} className={styles.tableRow}>
                  <span className={styles.orderId}>{p.orderId}</span>
                  <span className={styles.batchId}>{p.razorpayPaymentId || p.razorpayOrderId}</span>
                  <span>{p.paymentMethod || '—'}</span>
                  <span className={styles.amount}>₹{(p.amount ?? 0).toLocaleString('en-IN')}</span>
                  <span>{p.paymentMode}</span>
                  <span>{p.refundStatus}</span>
                  <StatusBadge status={p.paymentStatus} />
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </BuyerLayout>
  );
};

export default PurchaseHistory;
