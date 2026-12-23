import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import FarmerLayout from '../../layouts/FarmerLayout';
import Button from '../../components/common/Button';
import Input, { Select } from '../../components/common/Input';
import { X, ImageIcon, AlertCircle, CheckCircle } from 'lucide-react';
import { batchService } from '../../services/batchService';
import { mlService } from '../../services/mlService';
import styles from './CreateBatch.module.css';

const DEFAULT_CROPS = [
  'Tomato', 'Potato', 'Onion', 'Carrot', 'Cabbage', 'Cauliflower',
  'Brinjal', 'Capsicum', 'Green Chilli', 'Cucumber', 'Beans', 'Okra',
  'Spinach', 'Radish', 'Beetroot', 'Pumpkin', 'Bottle Gourd',
  'Bitter Gourd', 'Green Peas', 'Sweet Corn',
];
const UNITS = ['kg', 'quintal', 'ton'];
const STEPS = ['Batch Details', 'Upload Image', 'Submit'];

const CreateBatch = () => {
  const navigate = useNavigate();
  const { user } = useAuth();

  const [step, setStep] = useState(0);
  const [crops, setCrops] = useState(DEFAULT_CROPS.map((c) => ({ crop: c, supported: c === 'Tomato' })));
  const [predictions, setPredictions] = useState([]);
  const [analyzing, setAnalyzing] = useState(false);
  const [previewMl, setPreviewMl] = useState(null);
  const [form, setForm] = useState({
    cropType: '', quantity: '', unit: 'kg', harvestDate: '', location: '',
  });
  const [image, setImage] = useState(null);
  const [preview, setPreview] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [createdBatch, setCreatedBatch] = useState(null);
  const [mlData, setMlData] = useState(null);

  useEffect(() => {
    mlService.getCrops().then((list) => {
      if (Array.isArray(list) && list.length > 0) setCrops(list);
    }).catch(() => {});
    mlService.getPredictions({ limit: 5 }).then((rows) => {
      if (Array.isArray(rows)) setPredictions(rows);
    }).catch(() => {});
  }, []);

  const handleAnalyzePreview = async () => {
    if (!image || !form.cropType) return;
    setError('');
    setAnalyzing(true);
    setPreviewMl(null);
    try {
      const res = await mlService.analyze(image, form.cropType);
      setPreviewMl(res);
      mlService.getPredictions({ limit: 5 }).then((rows) => {
        if (Array.isArray(rows)) setPredictions(rows);
      }).catch(() => {});
    } catch (err) {
      const msg = err.response?.data?.detail || err.message || 'Quality assessment unavailable for this crop.';
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg));
    } finally {
      setAnalyzing(false);
    }
  };

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  // ── Step 0 validation ──────────────────────────────────────────────────────
  const validateStep0 = () => {
    const e = {};
    if (!form.cropType) e.cropType = 'Select a crop type';
    if (!form.quantity || Number(form.quantity) <= 0) e.quantity = 'Enter a valid quantity';
    if (!form.harvestDate) e.harvestDate = 'Select harvest date';
    if (!form.location.trim()) e.location = 'Enter farm location';
    setFieldErrors(e);
    return Object.keys(e).length === 0;
  };

  // ── Image handling ─────────────────────────────────────────────────────────
  const handleImageSelect = (e) => {
    e.preventDefault();
    const file = e.dataTransfer?.files[0] || e.target.files?.[0];
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      setError('Please upload a valid image file (JPG, PNG, WEBP)');
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setError('Image must be smaller than 10 MB');
      return;
    }
    setImage(file);
    setPreview(URL.createObjectURL(file));
    setError('');
  };

  const removeImage = (e) => {
    e.stopPropagation();
    setImage(null);
    setPreview('');
  };

  // ── Final submit ───────────────────────────────────────────────────────────
  const handleSubmit = async () => {
    setError('');
    setSubmitting(true);
    try {
      const batch = await batchService.create(
        {
          cropType: form.cropType,
          quantity: Number(form.quantity),
          unit: form.unit,
          harvestDate: form.harvestDate,
          location: form.location,
          // farmerName and farmerEmail automatically derived from JWT token on backend
        },
        image,
      );

      // Backend automatically runs ML analysis and saves results to database
      // Extract ML data from batch response
      const mlData = batch?.grade ? {
        grade: batch.grade,
        confidence: batch.confidence,
        predictedPrice: batch.predictedPrice
      } : null;

      setCreatedBatch(batch);
      setMlData(mlData);
      setStep(2);
    } catch (err) {
      const msg =
        err.response?.data?.detail ||
        err.message ||
        'Failed to create batch. Please try again.';
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <FarmerLayout>
      <div className={styles.page}>
        <div className={styles.pageHead}>
          <h1 className={styles.title}>Create New Batch</h1>
          <p className={styles.subtitle}>Submit your crop details to register a new batch</p>
        </div>

        {/* Stepper */}
        <div className={styles.stepper}>
          {STEPS.map((s, i) => (
            <div key={s} className={styles.stepItem}>
              <div className={`${styles.stepCircle} ${i < step ? styles.done : i === step ? styles.active : ''}`}>
                {i < step ? '✓' : i + 1}
              </div>
              <span className={`${styles.stepLabel} ${i === step ? styles.activeLabel : ''}`}>{s}</span>
              {i < STEPS.length - 1 && <div className={`${styles.stepLine} ${i < step ? styles.doneLine : ''}`} />}
            </div>
          ))}
        </div>

        <div className={styles.card}>
          {error && (
            <div className={styles.errorBox}>
              <AlertCircle size={16} /><span>{error}</span>
            </div>
          )}

          {/* ── Step 0: Batch Details ── */}
          {step === 0 && (
            <div className={styles.formGrid}>
              <Select label="Crop Type *" value={form.cropType} onChange={set('cropType')} error={fieldErrors.cropType}>
                <option value="">Select crop</option>
                {crops.filter((c) => c.supported).map((c) => (
                  <option key={c.crop} value={c.crop}>
                    {c.crop}
                  </option>
                ))}
              </Select>
              <div className={styles.row}>
                <Input
                  label="Quantity *" type="number" placeholder="e.g. 500"
                  value={form.quantity} onChange={set('quantity')} error={fieldErrors.quantity}
                />
                <Select label="Unit" value={form.unit} onChange={set('unit')}>
                  {UNITS.map((u) => <option key={u} value={u}>{u}</option>)}
                </Select>
              </div>
              <Input
                label="Harvest Date *" type="date"
                value={form.harvestDate} onChange={set('harvestDate')} error={fieldErrors.harvestDate}
              />
              <Input
                label="Farm Location *" placeholder="e.g. Karnataka"
                value={form.location} onChange={set('location')} error={fieldErrors.location}
              />
              <Button size="lg" onClick={() => { if (validateStep0()) setStep(1); }}>
                Continue to Image Upload
              </Button>
            </div>
          )}

          {/* ── Step 1: Image Upload ── */}
          {step === 1 && (
            <div className={styles.uploadSection}>
              <div
                className={`${styles.dropzone} ${preview ? styles.hasImage : ''}`}
                onDrop={handleImageSelect}
                onDragOver={(e) => e.preventDefault()}
                onClick={() => !preview && document.getElementById('imgInput').click()}
              >
                {preview ? (
                  <div className={styles.previewWrap}>
                    <img src={preview} alt="Crop preview" className={styles.previewImg} />
                    <button className={styles.removeImg} onClick={removeImage} title="Remove image">
                      <X size={16} />
                    </button>
                  </div>
                ) : (
                  <div className={styles.dropContent}>
                    <ImageIcon size={40} className={styles.dropIcon} />
                    <p className={styles.dropTitle}>Drop crop image here</p>
                    <p className={styles.dropHint}>or click to browse · JPG, PNG, WEBP · max 10 MB</p>
                  </div>
                )}
              </div>
              <input id="imgInput" type="file" accept="image/*" hidden onChange={handleImageSelect} />

              <div className={styles.summaryBox}>
                <p className={styles.summaryTitle}>Batch Summary</p>
                <div className={styles.summaryGrid}>
                  <span className={styles.summaryLabel}>Crop</span><span>{form.cropType}</span>
                  <span className={styles.summaryLabel}>Quantity</span><span>{form.quantity} {form.unit}</span>
                  <span className={styles.summaryLabel}>Harvest Date</span><span>{form.harvestDate}</span>
                  <span className={styles.summaryLabel}>Location</span><span>{form.location}</span>
                  <span className={styles.summaryLabel}>Image</span>
                  <span>{image ? <span className={styles.imageOk}><CheckCircle size={14} /> {image.name}</span> : <span className={styles.imageNone}>No image (optional)</span>}</span>
                </div>
              </div>

              {previewMl && (
                <div className={styles.mlResultCard}>
                  <div className={styles.mlResultHeader}>
                    <span className={styles.mlResultTitle}>Quality Assessment ({previewMl.modelName})</span>
                    <span className={styles.summaryLabel}>v{previewMl.modelVersion}</span>
                  </div>
                  <div className={styles.mlGrid}>
                    <div className={styles.mlMetric}>
                      <span className={styles.metricLabel}>Quality</span>
                      <span className={styles.metricValue}>{previewMl.qualityCategory}</span>
                    </div>
                    <div className={styles.mlMetric}>
                      <span className={styles.metricLabel}>Grade</span>
                      <span className={`${styles.metricValue} ${styles[`gradeVal${previewMl.grade}`] || styles.gradeValB}`}>
                        Grade {previewMl.grade}
                      </span>
                    </div>
                    <div className={styles.mlMetric}>
                      <span className={styles.metricLabel}>Confidence</span>
                      <span className={styles.metricValue}>{previewMl.confidence}%</span>
                    </div>
                  </div>
                  {previewMl.lowConfidenceWarning && (
                    <p className={styles.priceDisclaimer}>{previewMl.warning}</p>
                  )}
                </div>
              )}

              <div className={styles.btnRow}>
                <Button variant="secondary" onClick={() => { setStep(0); setError(''); }}>Back</Button>
                {image && (
                  <Button variant="secondary" loading={analyzing} onClick={handleAnalyzePreview}>
                    {analyzing ? 'Assessing...' : 'Assess Quality'}
                  </Button>
                )}
                <Button loading={submitting} onClick={handleSubmit}>
                  {submitting ? 'Creating batch...' : 'Create Batch'}
                </Button>
              </div>
            </div>
          )}

          {/* ── Step 2: Result Card ── */}
          {step === 2 && createdBatch && (
            <div className={styles.resultSection}>
              <CheckCircle size={48} className={styles.successIcon} />
              <div>
                <h2 className={styles.resultTitle}>Batch Registered Successfully!</h2>
                <p className={styles.resultBatchId}>Batch ID: {createdBatch.batchId}</p>
              </div>

              <div className={styles.mlResultCard}>
                <div className={styles.mlResultHeader}>
                  <span className={styles.mlResultTitle}>Crop Quality & Pricing Assessment</span>
                  <span className={styles.summaryLabel}>{form.cropType}</span>
                </div>

                {mlData ? (
                  <>
                    <div className={styles.mlGrid}>
                      <div className={styles.mlMetric}>
                        <span className={styles.metricLabel}>Quality Grade</span>
                        <span className={`${styles.metricValue} ${styles[`gradeVal${mlData.grade}`] || styles.gradeValB}`}>
                          Grade {mlData.grade}
                        </span>
                      </div>
                      <div className={styles.mlMetric}>
                        <span className={styles.metricLabel}>ML Confidence</span>
                        <span className={styles.metricValue}>
                          {mlData.confidence != null ? `${mlData.confidence}%` : '—'}
                        </span>
                      </div>
                      <div className={styles.mlMetric}>
                        <span className={styles.metricLabel}>Estimated Price</span>
                        <span className={`${styles.metricValue} ${styles.priceVal}`}>
                          {mlData.predictedPrice != null ? `₹${mlData.predictedPrice}/kg` : '—'}
                        </span>
                      </div>
                    </div>
                    <p className={styles.priceDisclaimer}>
                      Rule-based demo estimate — not a live market price.
                    </p>
                  </>
                ) : (
                  <div className={styles.unavailableNotice}>
                    <AlertCircle size={18} />
                    <span>Analysis results unavailable</span>
                  </div>
                )}
              </div>

              <div className={styles.summaryBox} style={{ marginTop: '1rem', width: '100%' }}>
                <p className={styles.summaryTitle}>Decentralized Storage (IPFS / Pinata)</p>
                <div className={styles.summaryGrid}>
                  <span className={styles.summaryLabel}>IPFS CID</span>
                  <span>
                    {createdBatch.ipfsHash ? (
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem' }}>
                        <code>{createdBatch.ipfsHash}</code>
                        <button
                          type="button"
                          onClick={() => navigator.clipboard?.writeText(createdBatch.ipfsHash)}
                          style={{ cursor: 'pointer', fontSize: '0.75rem', padding: '0.15rem 0.45rem' }}
                        >
                          Copy CID
                        </button>
                        <a href={`https://gateway.pinata.cloud/ipfs/${createdBatch.ipfsHash}`} target="_blank" rel="noreferrer">
                          Gateway
                        </a>
                      </span>
                    ) : (
                      'Pending (Pinata credentials not configured or no image)'
                    )}
                  </span>
                </div>
              </div>

              <div className={styles.btnRow}>
                <Button variant="secondary" onClick={() => navigate('/farmer/batches')}>
                  Go to My Batches
                </Button>
                <Button onClick={() => navigate(`/farmer/batch/${createdBatch.batchId}`)}>
                  View Batch Details
                </Button>
              </div>
            </div>
          )}
        </div>

        <div className={styles.infoNote}>
          <p>🤖 ML grading, 🌐 IPFS storage, and ⛓️ blockchain registration will run automatically after batch creation.</p>
        </div>

        {predictions.length > 0 && (
          <div className={styles.card} style={{ marginTop: '1rem' }}>
            <p className={styles.summaryTitle}>Recent ML Prediction History</p>
            <div className={styles.summaryGrid}>
              {predictions.map((p) => (
                <div key={p.predictionId} style={{ display: 'contents' }}>
                  <span className={styles.summaryLabel}>{p.cropName} ({p.predictionId})</span>
                  <span>{p.qualityCategory} · Grade {p.qualityGrade} · {p.confidence}% ({p.modelName})</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </FarmerLayout>
  );
};

export default CreateBatch;
