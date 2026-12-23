import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import BuyerLayout from '../../layouts/BuyerLayout';
import Button from '../../components/common/Button';
import { batchService } from '../../services/batchService';
import { paymentService } from '../../services/paymentService';
import { PageLoader } from '../../components/common/Spinner';
import { GradeBadge } from '../../components/common/Badge';
import { Shield, CreditCard, AlertCircle, CheckCircle } from 'lucide-react';
import styles from './Checkout.module.css';

const Checkout = () => {
  const { batchId } = useParams();
  const navigate = useNavigate();
  const [batch, setBatch] = useState(null);
  const [loading, setLoading] = useState(true);
  const [paying, setPaying] = useState(false);
  const [payState, setPayState] = useState('idle'); // idle | processing | success | failed
  const [txInfo, setTxInfo] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    batchService.getById(batchId).then((b) => { setBatch(b); setLoading(false); });
  }, [batchId]);

  const handlePay = async () => {
    setError('');
    setPaying(true);
    setPayState('processing');
    try {
      // Try genuine Razorpay /api/payments/create-order first
      let rzpSession = null;
      try {
        rzpSession = await paymentService.createPaymentOrder(batchId, batch.quantity);
      } catch (err) {
        if (err.response?.status !== 503) throw err;
      }

      if (rzpSession && rzpSession.razorpayOrderId) {
        const options = {
          key: rzpSession.keyId,
          amount: rzpSession.amountPaise,
          currency: rzpSession.currency || 'INR',
          order_id: rzpSession.razorpayOrderId,
          name: 'AgriTrust ML',
          description: `${batch.cropType} — ${batch.quantity} ${batch.unit}`,
          handler: async (response) => {
            const ver = await paymentService.verifyRazorpayPayment({
              orderId: rzpSession.orderId,
              razorpay_order_id: response.razorpay_order_id,
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_signature: response.razorpay_signature,
            });
            setTxInfo(ver);
            setPayState('success');
            setTimeout(() => navigate('/buyer/orders'), 2500);
          },
          modal: {
            ondismiss: () => {
              setPayState('idle');
              setPaying(false);
              setError('Payment cancelled');
            },
          },
        };
        paymentService.initiateRazorpay(options);
        return;
      }

      // Fallback to /api/orders dev simulation when Razorpay keys are not configured
      const order = await paymentService.createOrder(batchId, batch.predictedPrice * batch.quantity, batch.quantity);
      const orderId = order.orderId;
      const paySession = await paymentService.initiatePayment(orderId);

      await new Promise((r) => setTimeout(r, 1500));
      const ver = await paymentService.verifyPayment(orderId, {
        razorpay_order_id: paySession.razorpay_order_id,
        razorpay_payment_id: `pay_sim_${Date.now()}`,
        razorpay_signature: 'simulation',
      });
      setTxInfo({ orderId, razorpayPaymentId: ver.payment_ref || 'simulation' });
      setPayState('success');
      setTimeout(() => navigate('/buyer/orders'), 2500);
    } catch (err) {
      setPayState('failed');
      const msg = err.response?.data?.detail || err.message || 'Payment failed';
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg));
    } finally {
      setPaying(false);
    }
  };

  if (loading) return <BuyerLayout><PageLoader text="Loading checkout..." /></BuyerLayout>;
  if (!batch) return <BuyerLayout><div style={{ padding: '4rem', textAlign: 'center' }}>Batch not found</div></BuyerLayout>;

  const productTotal = batch.predictedPrice * batch.quantity;
  const deliveryCharge = productTotal < 500 ? 50 : 0;
  const total = productTotal + deliveryCharge;

  if (payState === 'success') return (
    <BuyerLayout>
      <div className={styles.resultPage}>
        <div className={styles.successCard}>
          <div className={styles.successIcon}><CheckCircle size={56} /></div>
          <h2 className={styles.successTitle}>Payment Successful!</h2>
          <p className={styles.successDesc}>Your purchase of <strong>{batch.cropType}</strong> ({batch.quantity} {batch.unit}) has been confirmed.</p>
          <p className={styles.successAmount}>₹{total.toLocaleString('en-IN')}</p>
          {txInfo?.razorpayPaymentId && (
            <p className={styles.redirectNote}>Transaction ID: <code>{txInfo.razorpayPaymentId}</code> · Order: {txInfo.orderId}</p>
          )}
          <p className={styles.redirectNote}>Redirecting to your orders...</p>
        </div>
      </div>
    </BuyerLayout>
  );

  if (payState === 'failed') return (
    <BuyerLayout>
      <div className={styles.resultPage}>
        <div className={styles.failedCard}>
          <div className={styles.failedIcon}><AlertCircle size={56} /></div>
          <h2 className={styles.failedTitle}>Payment Failed</h2>
          <p className={styles.failedDesc}>{error || 'Something went wrong. Please try again.'}</p>
          <Button onClick={() => setPayState('idle')}>Try Again</Button>
        </div>
      </div>
    </BuyerLayout>
  );

  return (
    <BuyerLayout>
      <div className={styles.page}>
        <h1 className={styles.title}>Checkout</h1>
        <div className={styles.layout}>
          {/* Order Summary */}
          <div className={styles.summary}>
            <h2 className={styles.sectionTitle}>Order Summary</h2>
            <div className={styles.batchCard}>
              <div className={styles.batchImg}>
                {batch.imageUrl ? <img src={batch.imageUrl} alt={batch.cropType} /> : <span>🌾</span>}
              </div>
              <div className={styles.batchInfo}>
                <p className={styles.batchId}>{batch.batchId}</p>
                <p className={styles.batchName}>{batch.cropType}</p>
                <p className={styles.batchMeta}>{batch.quantity} {batch.unit} · {batch.location} · Farmer: {batch.farmerName || 'Verified Farmer'}</p>
                <GradeBadge grade={batch.grade} />
              </div>
            </div>
            <div className={styles.priceBreakdown}>
              <div className={styles.priceRow}><span>Price per kg</span><span>₹{batch.predictedPrice}</span></div>
              <div className={styles.priceRow}><span>Quantity</span><span>{batch.quantity} {batch.unit}</span></div>
              <div className={styles.priceRow}><span>Delivery charge</span><span>₹{deliveryCharge}</span></div>
              <div className={`${styles.priceRow} ${styles.totalRow}`}><span>Total</span><span>₹{total.toLocaleString('en-IN')}</span></div>
            </div>
            <div className={styles.trustBadge}><Shield size={16} /><span>Secured by blockchain verification</span></div>
          </div>

          {/* Payment */}
          <div className={styles.paymentSection}>
            <h2 className={styles.sectionTitle}>Payment</h2>
            <div className={styles.razorpayNote}>
              <CreditCard size={20} />
              <div>
                <p className={styles.razorpayTitle}>Pay via Razorpay</p>
                <p className={styles.razorpayDesc}>UPI, Cards, Net Banking, Wallets accepted</p>
              </div>
            </div>
            {payState === 'processing' && (
              <div className={styles.processingBox}>
                <div className={styles.paySpinner} />
                <p>Processing payment via Razorpay...</p>
                <p className={styles.processingNote}>Do not close this window</p>
              </div>
            )}
            {error && <div className={styles.errorBox}><AlertCircle size={16} /><span>{error}</span></div>}
            <Button size="lg" fullWidth loading={paying} onClick={handlePay} icon={<CreditCard size={18} />}>
              Pay ₹{total.toLocaleString('en-IN')}
            </Button>
            <p className={styles.mockNote}>⚠️ Mock payment — Razorpay integration pending backend</p>
          </div>
        </div>
      </div>
    </BuyerLayout>
  );
};

export default Checkout;
