import { useState } from 'react';
import BuyerLayout from '../../layouts/BuyerLayout';
import { batchService } from '../../services/batchService';
import { GradeBadge, StatusBadge } from '../../components/common/Badge';
import Button from '../../components/common/Button';
import Input from '../../components/common/Input';
import TraceabilityTimeline from '../../components/batch/TraceabilityTimeline';
import { Shield, Search, CheckCircle, ExternalLink, Clock, AlertCircle } from 'lucide-react';
import styles from './BuyerVerify.module.css';

const BuyerVerify = () => {
  const [batchId, setBatchId] = useState('');
  const [batch, setBatch] = useState(null);
  const [traceability, setTraceability] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const verify = async () => {
    if (!batchId.trim()) return;
    setError(''); setBatch(null); setLoading(true);
    try {
      const [b, t] = await Promise.all([
        batchService.verify(batchId.trim()),
        batchService.getTraceability(batchId.trim()),
      ]);
      setBatch(b); setTraceability(t);
    } catch {
      setError('Batch not found or verification failed. Check the Batch ID.');
    } finally {
      setLoading(false);
    }
  };

  const hasTx = batch?.blockchainTxHash?.startsWith('0x');

  return (
    <BuyerLayout>
      <div className={styles.page}>
        <div className={styles.header}>
          <div className={styles.headerIcon}><Shield size={28} /></div>
          <div>
            <h1 className={styles.title}>Verify Batch</h1>
            <p className={styles.subtitle}>Confirm blockchain authenticity before purchasing</p>
          </div>
        </div>

        <div className={styles.searchCard}>
          <div className={styles.searchRow}>
            <Input
              placeholder="Enter Batch ID (e.g. TOM-2026-001)"
              value={batchId}
              onChange={(e) => setBatchId(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && verify()}
              icon={<Search size={16} />}
            />
            <Button loading={loading} onClick={verify}>Verify</Button>
          </div>
          {error && <p className={styles.error}>{error}</p>}
          <p className={styles.hint}>Try: TOM-2026-001 · POT-2026-002 · ONI-2026-003</p>
        </div>

        {batch && (
          <div className={styles.result}>
            {/* Status banner based on real tx hash */}
            {hasTx ? (
              <div className={styles.verifiedBanner}>
                <CheckCircle size={20} />
                <span>Batch <strong>{batch.batchId}</strong> is confirmed on blockchain</span>
              </div>
            ) : (
              <div className={styles.pendingBanner}>
                <Clock size={20} />
                <span>Batch <strong>{batch.batchId}</strong> exists in database but is <strong>pending</strong> blockchain registration</span>
              </div>
            )}

            <div className={styles.twoCol}>
              <div className={styles.card}>
                <h3 className={styles.cardTitle}>Batch Information</h3>
                <div className={styles.batchImg}>
                  {batch.imageUrl ? <img src={batch.imageUrl} alt={batch.cropType} /> : <span className={styles.emoji}>🌾</span>}
                </div>
                <div className={styles.infoList}>
                  {[
                    ['Batch ID', batch.batchId],
                    ['Crop', batch.cropType],
                    ['Quantity', `${batch.quantity} ${batch.unit}`],
                    ['Location', batch.location],
                    ['Farmer', batch.farmerName || '—'],
                    ['Harvest Date', new Date(batch.harvestDate).toLocaleDateString('en-IN')],
                    ['Price', batch.predictedPrice != null ? `₹${batch.predictedPrice}/kg` : 'Pending analysis'],
                  ].map(([label, value]) => (
                    <div key={label} className={styles.infoRow}>
                      <span className={styles.infoLabel}>{label}</span>
                      <span className={styles.infoValue}>{value}</span>
                    </div>
                  ))}
                  <div className={styles.infoRow}>
                    <span className={styles.infoLabel}>Grade</span>
                    {batch.grade ? <GradeBadge grade={batch.grade} /> : <span style={{ fontSize: '0.8rem', color: 'var(--gray-400)', fontStyle: 'italic' }}>Pending</span>}
                  </div>
                  <div className={styles.infoRow}>
                    <span className={styles.infoLabel}>Status</span>
                    <StatusBadge status={batch.status} />
                  </div>
                </div>
              </div>

              <div className={styles.rightCol}>
                <div className={styles.card}>
                  <h3 className={styles.cardTitle}>Blockchain &amp; IPFS</h3>

                  {/* TX Hash — only real 0x hashes, never fabricated */}
                  <div className={styles.hashBox}>
                    <p className={styles.hashLabel}>TX Hash</p>
                    {hasTx ? (
                      <div className={styles.hashRow}>
                        <code className={styles.hashVal}>{batch.blockchainTxHash}</code>
                        <span title="Local Hardhat node — no public explorer" style={{ color: 'var(--accent)', display: 'flex', cursor: 'help' }}>
                          <ExternalLink size={13} />
                        </span>
                      </div>
                    ) : (
                      <span style={{ display: 'flex', alignItems: 'center', gap: '0.375rem', color: '#b45309', fontSize: '0.8rem' }}>
                        <Clock size={12} /> Pending — not yet committed
                      </span>
                    )}
                  </div>

                  {/* IPFS CID */}
                  <div className={styles.hashBox}>
                    <p className={styles.hashLabel}>IPFS CID</p>
                    {batch.ipfsHash ? (
                      <div className={styles.hashRow}>
                        <code className={styles.hashVal}>{batch.ipfsHash}</code>
                        <a href={`https://ipfs.io/ipfs/${batch.ipfsHash}`} target="_blank" rel="noreferrer" className={styles.extLink}><ExternalLink size={13} /></a>
                      </div>
                    ) : (
                      <span style={{ display: 'flex', alignItems: 'center', gap: '0.375rem', color: 'var(--gray-400)', fontSize: '0.8rem', fontStyle: 'italic' }}>
                        <AlertCircle size={12} /> Not uploaded to IPFS
                      </span>
                    )}
                  </div>
                </div>
                <div className={styles.card}>
                  <h3 className={styles.cardTitle}>Traceability</h3>
                  <TraceabilityTimeline stages={traceability} />
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </BuyerLayout>
  );
};

export default BuyerVerify;


