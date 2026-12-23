import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import FarmerLayout from '../../layouts/FarmerLayout';
import { StatusBadge } from '../../components/common/Badge';
import Button from '../../components/common/Button';
import { batchService } from '../../services/batchService';
import { PageLoader } from '../../components/common/Spinner';
import QRCodeDisplay from '../../components/batch/QRCodeDisplay';
import TraceabilityTimeline from '../../components/batch/TraceabilityTimeline';
import { ArrowLeft, ExternalLink, Copy, CheckCircle, Clock, AlertCircle } from 'lucide-react';
import styles from './BatchDetail.module.css';

const Pending = () => <span className={styles.pending}><Clock size={12} /> Pending</span>;

const BatchDetail = () => {
  const { batchId } = useParams();
  const [batch, setBatch] = useState(null);
  const [traceability, setTraceability] = useState([]);
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState('');
  const [tab, setTab] = useState('details');

  useEffect(() => {
    Promise.all([
      batchService.getById(batchId),
      batchService.getTraceability(batchId),
    ])
      .then(([b, t]) => { setBatch(b); setTraceability(t); })
      .catch(() => setBatch(null))
      .finally(() => setLoading(false));
  }, [batchId]);

  const copy = (text, key) => {
    navigator.clipboard.writeText(text);
    setCopied(key);
    setTimeout(() => setCopied(''), 2000);
  };

  // Build image URL — backend serves from /uploads/
  const imageUrl = batch?.imageUrl
    ? batch.imageUrl.startsWith('http')
      ? batch.imageUrl
      : `${import.meta.env.VITE_API_URL || 'http://localhost:8000'}${batch.imageUrl}`
    : null;

  // ML results: read from backend batch fields (persisted in database)
  const grade = batch?.grade || null;
  const confidence = batch?.confidence ?? null;
  const predictedPrice = batch?.predictedPrice ?? null;

  if (loading) return <FarmerLayout><PageLoader text="Loading batch details..." /></FarmerLayout>;
  if (!batch) return (
    <FarmerLayout>
      <div className={styles.notFound}>
        <p>Batch not found.</p>
        <Link to="/farmer/batches"><Button variant="outline" size="sm">Back to My Batches</Button></Link>
      </div>
    </FarmerLayout>
  );

  return (
    <FarmerLayout>
      <div className={styles.page}>
        <div className={styles.pageHead}>
          <Link to="/farmer/batches" className={styles.back}><ArrowLeft size={16} /> Back to Batches</Link>
          <StatusBadge status={batch.status} />
        </div>

        {/* Hero */}
        <div className={styles.hero}>
          <div className={styles.heroImg}>
            {imageUrl
              ? <img src={imageUrl} alt={batch.cropType} />
              : <span className={styles.emoji}>🌾</span>}
          </div>
          <div className={styles.heroInfo}>
            <p className={styles.batchIdLabel}>{batch.batchId}</p>
            <h1 className={styles.cropTitle}>{batch.cropType}</h1>
            <p className={styles.meta}>
              {batch.quantity} {batch.unit} · {batch.location} · Harvested {new Date(batch.harvestDate).toLocaleDateString('en-IN')}
            </p>
            <div className={styles.grades}>
              {grade ? (
                <span className={`${styles.gradeBadge} ${styles[`grade${grade}`] || styles.gradeB}`}>Grade {grade}</span>
              ) : (
                <span className={styles.pendingBadge}><AlertCircle size={13} /> Analysis results unavailable</span>
              )}
              {confidence != null && (
                <span className={styles.conf}>Confidence: {confidence}%</span>
              )}
              {predictedPrice != null ? (
                <div className={styles.priceContainer}>
                  <span className={styles.priceBig}>₹{predictedPrice}/kg</span>
                  <span className={styles.priceDisclaimer}>Rule-based demo estimate — not a live market price.</span>
                </div>
              ) : (
                <span className={styles.priceNA}>Price: Analysis results unavailable</span>
              )}
            </div>
          </div>
        </div>

        {/* Tabs */}
        <div className={styles.tabs}>
          {['details', 'blockchain', 'qr', 'traceability'].map((t) => (
            <button key={t} className={`${styles.tab} ${tab === t ? styles.activeTab : ''}`} onClick={() => setTab(t)}>
              {t.charAt(0).toUpperCase() + t.slice(1)}
            </button>
          ))}
        </div>

        <div className={styles.tabContent}>
          {tab === 'details' && (
            <div className={styles.detailsGrid}>
              <InfoRow label="Batch ID" value={batch.batchId} />
              <InfoRow label="Crop Type" value={batch.cropType} />
              <InfoRow label="Quantity" value={`${batch.quantity} ${batch.unit}`} />
              <InfoRow label="Harvest Date" value={new Date(batch.harvestDate).toLocaleDateString('en-IN')} />
              <InfoRow label="Location" value={batch.location} />
              <InfoRow label="Farmer" value={batch.farmerName || '—'} />
              <InfoRow label="Quality Grade" value={grade ? `Grade ${grade}` : 'Analysis results unavailable'} highlight={!!grade} pending={!grade} />
              <InfoRow label="Confidence" value={confidence != null ? `${confidence}%` : 'Analysis results unavailable'} pending={confidence == null} />
              <InfoRow label="Estimated Price" value={predictedPrice != null ? `₹${predictedPrice}/kg` : 'Analysis results unavailable'} highlight={!!predictedPrice} pending={predictedPrice == null} />
              <InfoRow label="Status" value={batch.status} />
              <InfoRow label="Created" value={batch.createdAt ? new Date(batch.createdAt).toLocaleString('en-IN') : '—'} />
            </div>
          )}

          {tab === 'blockchain' && (
            <div className={styles.blockchainSection}>
              {batch.blockchainTxHash ? (
                <>
                  <div className={styles.verifiedBanner}><CheckCircle size={20} /> Batch verified on blockchain</div>
                  <HashRow label="Blockchain TX Hash" value={batch.blockchainTxHash} onCopy={() => copy(batch.blockchainTxHash, 'tx')} copied={copied === 'tx'} />
                </>
              ) : (
                <div className={styles.pendingBanner}><Clock size={18} /> Blockchain registration pending — will run after ML grading</div>
              )}
              {batch.ipfsHash ? (
                <HashRow label="IPFS Hash" value={batch.ipfsHash} onCopy={() => copy(batch.ipfsHash, 'ipfs')} copied={copied === 'ipfs'} link={`https://ipfs.io/ipfs/${batch.ipfsHash}`} />
              ) : (
                <div className={styles.pendingField}><Clock size={14} /> IPFS upload pending</div>
              )}
              {batch.farmerEmail && (
                <HashRow label="Farmer Email" value={batch.farmerEmail} onCopy={() => copy(batch.farmerEmail, 'email')} copied={copied === 'email'} />
              )}
            </div>
          )}

          {tab === 'qr' && (
            <div className={styles.qrSection}>
              <QRCodeDisplay batchId={batch.batchId} />
            </div>
          )}

          {tab === 'traceability' && (
            <TraceabilityTimeline stages={traceability} />
          )}
        </div>
      </div>
    </FarmerLayout>
  );
};

const InfoRow = ({ label, value, highlight, pending }) => (
  <div className={styles.infoRow}>
    <span className={styles.infoLabel}>{label}</span>
    {pending || value == null
      ? <span className={styles.pendingValue}><Clock size={12} /> Pending</span>
      : <span className={`${styles.infoValue} ${highlight ? styles.highlight : ''}`}>{value}</span>}
  </div>
);

const HashRow = ({ label, value, onCopy, copied, link }) => (
  <div className={styles.hashRow}>
    <p className={styles.hashLabel}>{label}</p>
    <div className={styles.hashValue}>
      <code className={styles.hashCode}>{value}</code>
      <button className={styles.copyBtn} onClick={onCopy}>{copied ? <CheckCircle size={14} /> : <Copy size={14} />}</button>
      {link && <a href={link} target="_blank" rel="noreferrer" className={styles.extLink}><ExternalLink size={14} /></a>}
    </div>
  </div>
);

export default BatchDetail;
