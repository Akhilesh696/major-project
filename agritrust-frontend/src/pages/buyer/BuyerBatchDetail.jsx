import { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import BuyerLayout from '../../layouts/BuyerLayout';
import { GradeBadge, StatusBadge } from '../../components/common/Badge';
import Button from '../../components/common/Button';
import { batchService } from '../../services/batchService';
import { PageLoader } from '../../components/common/Spinner';
import TraceabilityTimeline from '../../components/batch/TraceabilityTimeline';
import { ArrowLeft, Shield, CheckCircle, ExternalLink, Copy } from 'lucide-react';
import styles from './BuyerBatchDetail.module.css';

const BuyerBatchDetail = () => {
  const { batchId } = useParams();
  const navigate = useNavigate();
  const [batch, setBatch] = useState(null);
  const [traceability, setTraceability] = useState([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState('details');
  const [copied, setCopied] = useState('');

  useEffect(() => {
    Promise.all([batchService.getById(batchId), batchService.getTraceability(batchId)])
      .then(([b, t]) => { setBatch(b); setTraceability(t); })
      .finally(() => setLoading(false));
  }, [batchId]);

  const copy = (text, key) => { navigator.clipboard.writeText(text); setCopied(key); setTimeout(() => setCopied(''), 2000); };

  if (loading) return <BuyerLayout><PageLoader text="Loading batch..." /></BuyerLayout>;
  if (!batch) return <BuyerLayout><div style={{ padding: '4rem', textAlign: 'center', color: 'var(--gray-500)' }}>Batch not found</div></BuyerLayout>;

  const totalPrice = batch.predictedPrice * batch.quantity;

  return (
    <BuyerLayout>
      <div className={styles.page}>
        <div className={styles.pageHead}>
          <Link to="/buyer/marketplace" className={styles.back}><ArrowLeft size={16} /> Back to Marketplace</Link>
          <StatusBadge status={batch.status} />
        </div>

        <div className={styles.hero}>
          <div className={styles.heroImg}>
            {batch.imageUrl ? <img src={batch.imageUrl} alt={batch.cropType} /> : <span className={styles.emoji}>🌾</span>}
          </div>
          <div className={styles.heroInfo}>
            <p className={styles.batchIdLabel}>{batch.batchId}</p>
            <h1 className={styles.cropTitle}>{batch.cropType}</h1>
            <p className={styles.meta}>{batch.quantity} {batch.unit} · {batch.location} · by {batch.farmerName}</p>
            <div className={styles.grades}>
              <GradeBadge grade={batch.grade} />
              <span className={styles.conf}>Confidence: {batch.confidence}%</span>
            </div>
            <div className={styles.priceBox}>
              <div>
                <p className={styles.priceLabel}>Price per kg</p>
                <p className={styles.priceValue}>₹{batch.predictedPrice}</p>
              </div>
              <div>
                <p className={styles.priceLabel}>Total ({batch.quantity} {batch.unit})</p>
                <p className={styles.totalValue}>₹{totalPrice.toLocaleString('en-IN')}</p>
              </div>
            </div>
            {batch.status === 'Available' && (
              <Button size="lg" onClick={() => navigate(`/buyer/checkout/${batch.batchId}`)}>
                Purchase Batch — ₹{totalPrice.toLocaleString('en-IN')}
              </Button>
            )}
          </div>
        </div>

        <div className={styles.tabs}>
          {['details', 'verification', 'traceability'].map((t) => (
            <button key={t} className={`${styles.tab} ${tab === t ? styles.activeTab : ''}`} onClick={() => setTab(t)}>
              {t.charAt(0).toUpperCase() + t.slice(1)}
            </button>
          ))}
        </div>

        <div className={styles.tabContent}>
          {tab === 'details' && (
            <div className={styles.detailsGrid}>
              {[
                ['Batch ID', batch.batchId],
                ['Crop Type', batch.cropType],
                ['Quantity', `${batch.quantity} ${batch.unit}`],
                ['Harvest Date', new Date(batch.harvestDate).toLocaleDateString('en-IN')],
                ['Location', batch.location],
                ['Farmer', batch.farmerName],
                ['Quality Grade', batch.grade],
                ['Confidence', `${batch.confidence}%`],
                ['Predicted Price', `₹${batch.predictedPrice}/kg`],
                ['Listed On', new Date(batch.timestamp).toLocaleDateString('en-IN')],
              ].map(([label, value]) => (
                <div key={label} className={styles.infoRow}>
                  <span className={styles.infoLabel}>{label}</span>
                  <span className={styles.infoValue}>{value}</span>
                </div>
              ))}
            </div>
          )}

          {tab === 'verification' && (
            <div className={styles.verifySection}>
              <div className={styles.verifiedBanner}><CheckCircle size={20} /><span>Batch verified on blockchain</span></div>
              <div className={styles.verifyGrid}>
                <VerifyCard icon={<Shield size={20} />} title="Blockchain Record" value={batch.blockchainTxHash} onCopy={() => copy(batch.blockchainTxHash, 'tx')} copied={copied === 'tx'} />
                <VerifyCard icon="🌐" title="IPFS Image Hash" value={batch.ipfsHash} onCopy={() => copy(batch.ipfsHash, 'ipfs')} copied={copied === 'ipfs'} link={`https://ipfs.io/ipfs/${batch.ipfsHash}`} />
              </div>
            </div>
          )}

          {tab === 'traceability' && <TraceabilityTimeline stages={traceability} />}
        </div>
      </div>
    </BuyerLayout>
  );
};

const VerifyCard = ({ icon, title, value, onCopy, copied, link }) => (
  <div className={styles.verifyCard}>
    <div className={styles.verifyCardHead}>
      <span className={styles.verifyIcon}>{icon}</span>
      <span className={styles.verifyTitle}>{title}</span>
    </div>
    <div className={styles.verifyHash}>
      <code>{value}</code>
      <button className={styles.copyBtn} onClick={onCopy}>{copied ? <CheckCircle size={14} /> : <Copy size={14} />}</button>
      {link && <a href={link} target="_blank" rel="noreferrer" className={styles.extLink}><ExternalLink size={14} /></a>}
    </div>
  </div>
);

export default BuyerBatchDetail;
