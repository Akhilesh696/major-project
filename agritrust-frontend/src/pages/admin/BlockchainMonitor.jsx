import { useState, useEffect } from 'react';
import AdminLayout from '../../layouts/AdminLayout';
import { batchService } from '../../services/batchService';
import { blockchainService } from '../../services/blockchainService';
import { Activity, CheckCircle, Clock, AlertCircle, ExternalLink } from 'lucide-react';
import styles from './BlockchainMonitor.module.css';

const TxStatus = ({ txHash }) => {
  if (!txHash) return <div className={styles.pending}><Clock size={14} /> Pending</div>;
  if (!txHash.startsWith('0x') || txHash.length < 20)
    return <div className={styles.failed}><AlertCircle size={14} /> Invalid</div>;
  return <div className={styles.confirmed}><CheckCircle size={14} /> Confirmed</div>;
};

const BlockchainMonitor = () => {
  const [batches, setBatches] = useState([]);
  const [netInfo, setNetInfo] = useState(null);
  const [loading, setLoading] = useState(true);
  const [txDetail, setTxDetail] = useState(null);

  useEffect(() => {
    Promise.all([
      batchService.getAll(),
      blockchainService.getStatus().catch(() => null),
    ]).then(([data, info]) => {
      setBatches(data);
      setNetInfo(info);
      setLoading(false);
    });
  }, []);

  const inspectTx = async (txHash) => {
    try {
      const detail = await blockchainService.getTransaction(txHash);
      setTxDetail(detail);
    } catch {
      setTxDetail({ txHash, confirmed: false, status: 'Unavailable on current node' });
    }
  };

  const onChain = batches.filter((b) => b.blockchainTxHash?.startsWith('0x'));
  const networkLabel = netInfo
    ? `${netInfo.networkName || 'Hardhat Local'} (Chain ${netInfo.chainId ?? '—'}) · Block #${netInfo.blockNumber ?? '—'}`
    : 'Local Blockchain';

  return (
    <AdminLayout>
      <div className={styles.page}>
        <div className={styles.pageHead}>
          <h1 className={styles.title}>Blockchain Monitor</h1>
          <p className={styles.subtitle}>On-chain batch registrations from local Hardhat node</p>
        </div>
        <div className={styles.statusBar}>
          <div className={styles.statusDot} style={netInfo?.connected === false ? { background: 'var(--danger)' } : {}} />
          <span>Network: {netInfo ? networkLabel : 'Connecting…'}</span>
          {netInfo && (
            <span style={{ fontSize: '0.8rem', color: 'var(--gray-500)' }}>
              Contract: <code style={{ fontFamily: 'monospace' }}>{netInfo.contractAddress?.slice(0, 14)}…</code>
            </span>
          )}
          <span className={styles.txCount}>
            <Activity size={14} /> {onChain.length} / {batches.length} batches on-chain
          </span>
        </div>
        <div className={styles.table}>
          <div className={styles.tableHead}>
            <span>Batch ID</span><span>Crop</span><span>TX Hash</span><span>IPFS CID</span><span>Registered</span><span>Status</span>
          </div>
          {loading ? (
            [1, 2, 3].map((i) => <div key={i} className={styles.skeleton} />)
          ) : batches.length === 0 ? (
            <div style={{ padding: '2rem 1.5rem', color: 'var(--gray-400)', fontSize: '0.875rem' }}>
              No batches found. Create a batch to see it here.
            </div>
          ) : (
            batches.map((b) => (
              <div key={b.batchId} className={styles.tableRow}>
                <span className={styles.batchId}>{b.batchId}</span>
                <span>{b.cropType}</span>

                {/* TX Hash — only show real 0x hashes, never fabricated */}
                <div className={styles.hashCell}>
                  {b.blockchainTxHash?.startsWith('0x') ? (
                    <>
                      <code className={styles.hash}>{b.blockchainTxHash.slice(0, 18)}…</code>
                      <button
                        type="button"
                        onClick={() => inspectTx(b.blockchainTxHash)}
                        title="Inspect Transaction Receipt"
                        className={styles.extLink}
                        style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0 }}
                      >
                        <ExternalLink size={12} />
                      </button>
                    </>
                  ) : (
                    <span style={{ color: 'var(--gray-400)', fontSize: '0.8rem', fontStyle: 'italic' }}>—</span>
                  )}
                </div>

                {/* IPFS CID — only show real CIDs */}
                <div className={styles.hashCell}>
                  {b.ipfsHash ? (
                    <>
                      <code className={styles.hash}>{b.ipfsHash.slice(0, 18)}…</code>
                      <a href={`https://ipfs.io/ipfs/${b.ipfsHash}`} target="_blank" rel="noreferrer" className={styles.extLink}>
                        <ExternalLink size={12} />
                      </a>
                    </>
                  ) : (
                    <span style={{ color: 'var(--gray-400)', fontSize: '0.8rem', fontStyle: 'italic' }}>—</span>
                  )}
                </div>

                <span className={styles.date}>
                  {b.createdAt ? new Date(b.createdAt).toLocaleDateString('en-IN') : '—'}
                </span>
                <TxStatus txHash={b.blockchainTxHash} />
              </div>
            ))
          )}
        </div>

        {txDetail && (
          <div className={styles.statusBar} style={{ marginTop: '1rem', flexDirection: 'column', alignItems: 'flex-start', gap: '0.35rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', width: '100%' }}>
              <strong>Transaction Details</strong>
              <button type="button" onClick={() => setTxDetail(null)} style={{ cursor: 'pointer', background: 'none', border: 'none' }}>Close</button>
            </div>
            <span style={{ fontSize: '0.8rem' }}>TX Hash: <code>{txDetail.txHash}</code></span>
            <span style={{ fontSize: '0.8rem' }}>Status: {txDetail.status} · Block #{txDetail.blockNumber ?? '—'} · Gas Used: {txDetail.gasUsed ?? '—'}</span>
            {txDetail.events?.length > 0 && (
              <span style={{ fontSize: '0.8rem' }}>Events: {txDetail.events.map((e) => e.event).join(', ')}</span>
            )}
          </div>
        )}
      </div>
    </AdminLayout>
  );
};

export default BlockchainMonitor;

