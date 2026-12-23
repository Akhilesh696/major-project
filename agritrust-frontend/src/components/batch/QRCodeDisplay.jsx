import { QRCodeSVG } from 'qrcode.react';
import { useRef } from 'react';
import { Link } from 'react-router-dom';
import toast from 'react-hot-toast';
import Button from '../common/Button';
import { Download, Share2 } from 'lucide-react';
import styles from './QRCodeDisplay.module.css';

const QRCodeDisplay = ({ batchId }) => {
  const verifyUrl = `${window.location.origin}/verify/${batchId}`;
  const ref = useRef();

  const download = () => {
    const svg = ref.current?.querySelector('svg');
    if (!svg) return;
    const data = new XMLSerializer().serializeToString(svg);
    const blob = new Blob([data], { type: 'image/svg+xml' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = `${batchId}-qr.svg`; a.click();
    URL.revokeObjectURL(url);
    toast.success('QR code downloaded');
  };

  const handleShare = async () => {
    if (navigator.share) {
      try {
        await navigator.share({ title: `Batch ${batchId}`, url: verifyUrl });
        return;
      } catch {
        // User cancelled or share unsupported; fall back to copy
      }
    }
    try {
      await navigator.clipboard.writeText(verifyUrl);
      toast.success('Verification link copied to clipboard');
    } catch {
      toast.error('Could not copy verification link');
    }
  };

  return (
    <div className={styles.wrap}>
      <div className={styles.qrCard} ref={ref}>
        <div className={styles.qrHeader}>
          <span className={styles.qrLogo}>🌾 AgriTrust</span>
          <span className={styles.qrBatchId}>{batchId}</span>
        </div>
        <div className={styles.qrCode}>
          <QRCodeSVG value={verifyUrl} size={200} level="H" includeMargin={true} fgColor="#15803d" />
        </div>
        <p className={styles.qrHint}>Scan to verify batch authenticity</p>
        <Link to={`/verify/${batchId}`} className={styles.qrUrl}>{verifyUrl}</Link>
      </div>
      <div className={styles.actions}>
        <Button variant="outline" icon={<Download size={16} />} onClick={download}>Download QR</Button>
        <Button variant="secondary" icon={<Share2 size={16} />} onClick={handleShare}>Share</Button>
      </div>
    </div>
  );
};

export default QRCodeDisplay;
