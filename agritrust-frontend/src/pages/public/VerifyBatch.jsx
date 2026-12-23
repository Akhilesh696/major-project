import { useState, useEffect } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import PublicLayout from '../../layouts/PublicLayout';
import { batchService } from '../../services/batchService';
import { blockchainService } from '../../services/blockchainService';
import { ipfsService } from '../../services/ipfsService';
import { GradeBadge, StatusBadge } from '../../components/common/Badge';
import TraceabilityTimeline from '../../components/batch/TraceabilityTimeline';
import Button from '../../components/common/Button';
import Input from '../../components/common/Input';
import toast from 'react-hot-toast';
import { CheckCircle, Shield, Search, ExternalLink, Clock, AlertCircle, Copy } from 'lucide-react';
import styles from './VerifyBatch.module.css';

const VerifyBatch = () => {
  const { batchId: paramId } = useParams();
  const [searchParams] = useSearchParams();
  const [batchId, setBatchId] = useState(paramId || searchParams.get('id') || '');
  const [batch, setBatch] = useState(null);
  const [traceability, setTraceability] = useState([]);
  const [onChainData, setOnChainData] = useState(null);
  const [ipfsInfo, setIpfsInfo] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (paramId) verify(paramId);
  }, [paramId]);

  const verify = async (id) => {
    const target = id || batchId;
    if (!target.trim()) return;
    setError(''); setBatch(null); setOnChainData(null); setIpfsInfo(null); setLoading(true);
    try {
      const [b, t] = await Promise.all([
        batchService.verify(target.trim()),
        batchService.getTraceability(target.trim()),
      ]);
      setBatch(b);
      setTraceability(t);
      // Try on-chain verification — independent query to smart contract
      blockchainService.verify(target.trim())
        .then(setOnChainData)
        .catch(() => setOnChainData(null));
      // Query IPFS verification metadata
      ipfsService.verifyBatch(target.trim())
        .then(setIpfsInfo)
        .catch(() => setIpfsInfo(null));
    } catch {
      setError('Batch not found or verification failed');
    } finally {
      setLoading(false);
    }
  };

  // Determine blockchain status truthfully
  const hasTx = batch?.blockchainTxHash?.startsWith('0x');
  const blockchainStatus = !batch
    ? null
    : hasTx
    ? 'confirmed'
    : 'pending';

  return (
    <PublicLayout>
      <div className={styles.page}>
        <div className={styles.header}>
          <div className={styles.headerIcon}><Shield size={32} /></div>
          <h1 className={styles.title}>Batch Verification</h1>
          <p className={styles.subtitle}>Verify crop batch authenticity using blockchain and IPFS</p>
        </div>

        <div className={styles.searchCard}>
          <div className={styles.searchRow}>
            <Input placeholder="Enter Batch ID (e.g. TOM-2026-001)" value={batchId} onChange={(e) => setBatchId(e.target.value)} icon={<Search size={16} />} />
            <Button loading={loading} onClick={() => verify()} icon={<Search size={16} />}>Verify</Button>
          </div>
          {error && <p className={styles.error}>{error}</p>}
        </div>

        {batch && (
          <div className={styles.result}>
            {/* Status banner — honest based on actual tx hash */}
            {blockchainStatus === 'confirmed' ? (
              <div className={styles.verifiedBanner}>
                <CheckCircle size={22} />
                <div>
                  <p className={styles.verifiedTitle}>Batch Verified ✓</p>
                  <p className={styles.verifiedSub}>Registered on local blockchain — transaction confirmed</p>
                </div>
              </div>
            ) : (
              <div className={styles.pendingBanner}>
                <Clock size={22} />
                <div>
                  <p className={styles.verifiedTitle}>Blockchain Registration Pending</p>
                  <p className={styles.verifiedSub}>This batch exists in our database but has not yet been confirmed on-chain</p>
                </div>
              </div>
            )}

            <div className={styles.batchCard}>
              <div className={styles.batchImg}>
                {batch.imageUrl ? <img src={batch.imageUrl} alt={batch.cropType} /> : <span className={styles.emoji}>🌾</span>}
              </div>
              <div className={styles.batchDetails}>
                <div className={styles.batchTop}>
                  <span className={styles.batchIdLabel}>{batch.batchId}</span>
                  <StatusBadge status={batch.status} />
                </div>
                <h2 className={styles.cropName}>{batch.cropType}</h2>
                <p className={styles.meta}>{batch.quantity} {batch.unit} · {batch.location}</p>
                <p className={styles.meta}>Farmer: {batch.farmerName || '—'} · Harvested: {new Date(batch.harvestDate).toLocaleDateString('en-IN')}</p>
                <div className={styles.grades}>
                  {batch.grade ? <GradeBadge grade={batch.grade} /> : <span style={{ fontSize: '0.8rem', color: 'var(--gray-400)', fontStyle: 'italic' }}>Grade pending</span>}
                  {batch.confidence != null && <span className={styles.conf}>Confidence: {batch.confidence}%</span>}
                  {batch.predictedPrice != null && <span className={styles.price}>₹{batch.predictedPrice}/kg</span>}
                </div>
              </div>
            </div>

            <div className={styles.twoCol}>
              <div className={styles.infoSection}>
                <h3 className={styles.sectionTitle}>Blockchain Record</h3>

                {/* TX Hash — only display if genuinely a 0x hash */}
                <div className={styles.hashBox}>
                  <p className={styles.hashLabel}>Transaction Hash</p>
                  {hasTx ? (
                    <div className={styles.hashRow}>
                      <code className={styles.hashValue}>{batch.blockchainTxHash}</code>
                      <span title="Local Hardhat node — no public explorer" style={{ color: 'var(--accent)', display: 'flex', cursor: 'help' }}>
                        <ExternalLink size={14} />
                      </span>
                    </div>
                  ) : (
                    <span style={{ display: 'flex', alignItems: 'center', gap: '0.375rem', color: '#b45309', fontSize: '0.8rem' }}>
                      <Clock size={13} /> Pending — not yet committed to blockchain
                    </span>
                  )}
                </div>

                {/* IPFS CID */}
                <div className={styles.hashBox}>
                  <p className={styles.hashLabel}>IPFS Image CID</p>
                  {batch.ipfsHash ? (
                    <>
                      <div className={styles.hashRow}>
                        <code className={styles.hashValue}>{batch.ipfsHash}</code>
                        <button
                          type="button"
                          onClick={() => { navigator.clipboard.writeText(batch.ipfsHash); toast.success('CID copied'); }}
                          title="Copy CID"
                          className={styles.extLink}
                          style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0 }}
                        >
                          <Copy size={14} />
                        </button>
                        <a href={ipfsInfo?.gatewayUrl || `https://gateway.pinata.cloud/ipfs/${batch.ipfsHash}`} target="_blank" rel="noreferrer" className={styles.extLink} title="Open on IPFS Gateway"><ExternalLink size={14} /></a>
                      </div>
                      {ipfsInfo?.sha256Hash && (
                        <p style={{ fontSize: '0.72rem', color: 'var(--gray-500)', marginTop: '0.35rem', wordBreak: 'break-all' }}>
                          SHA-256: <code>{ipfsInfo.sha256Hash.slice(0, 24)}…</code> · Status: {ipfsInfo.uploadStatus || 'verified'}
                        </p>
                      )}
                    </>
                  ) : (
                    <span style={{ display: 'flex', alignItems: 'center', gap: '0.375rem', color: 'var(--gray-400)', fontSize: '0.8rem', fontStyle: 'italic' }}>
                      <AlertCircle size={13} /> Not uploaded to IPFS
                    </span>
                  )}
                </div>

                {/* On-chain data (live smart-contract read) */}
                {onChainData && (
                  <div className={styles.hashBox}>
                    <p className={styles.hashLabel}>On-Chain Grade</p>
                    <code className={styles.hashValue}>{onChainData.qualityGrade || '—'}</code>
                  </div>
                )}
                {onChainData?.farmer && (
                  <div className={styles.hashBox}>
                    <p className={styles.hashLabel}>Registered Farmer Address</p>
                    <code className={styles.hashValue}>{onChainData.farmer}</code>
                  </div>
                )}
              </div>

              <div className={styles.infoSection}>
                <h3 className={styles.sectionTitle}>Traceability</h3>
                <TraceabilityTimeline stages={traceability} />
              </div>
            </div>
          </div>
        )}

        {!batch && !loading && !error && (
          <div className={styles.placeholder}>
            <Shield size={64} className={styles.placeholderIcon} />
            <p>Enter a Batch ID above or scan a QR code to verify</p>
            <p className={styles.placeholderHint}>Try: TOM-2026-001</p>
          </div>
        )}
      </div>
    </PublicLayout>
  );
};

export default VerifyBatch;

