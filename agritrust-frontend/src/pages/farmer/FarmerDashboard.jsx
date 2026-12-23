import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import FarmerLayout from '../../layouts/FarmerLayout';
import StatCard from '../../components/common/StatCard';
import { StatusBadge, GradeBadge } from '../../components/common/Badge';
import Button from '../../components/common/Button';
import { batchService } from '../../services/batchService';
import { deliveryService } from '../../services/deliveryService';
import { marketService } from '../../services/marketService';
import { Package, PlusCircle, TrendingUp, CheckCircle, Clock, ArrowRight, BarChart3, Calculator } from 'lucide-react';
import styles from './FarmerDashboard.module.css';

const FarmerDashboard = () => {
  const { user } = useAuth();
  const [batches, setBatches] = useState([]);
  const [deliveries, setDeliveries] = useState([]);
  const [vegetables, setVegetables] = useState([]);
  const [selectedVeg, setSelectedVeg] = useState('Tomato');
  const [selectedState, setSelectedState] = useState('Karnataka');
  const [marketPrices, setMarketPrices] = useState([]);
  const [forecast, setForecast] = useState(null);
  const [recommendation, setRecommendation] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [profitForm, setProfitForm] = useState({ quantity: 500, grade: 'A', packaging: 150, other: 100 });
  const [profitResult, setProfitResult] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      batchService.getAll().catch(() => []),
      deliveryService.listDeliveries().catch(() => []),
      marketService.getVegetables().catch(() => []),
    ]).then(([b, d, v]) => {
      setBatches(b.slice(0, 5));
      setDeliveries(d.slice(0, 5));
      setVegetables(v);
      setLoading(false);
    });
  }, []);

  useEffect(() => {
    const st = selectedState === 'All' ? undefined : selectedState;
    Promise.all([
      marketService.getPrices({ vegetable: selectedVeg, state: st, limit: 6 }).catch(() => []),
      marketService.getForecast(selectedVeg, st || '').catch(() => null),
      marketService.getAnalytics(selectedVeg, st || '').catch(() => null),
      marketService.recommendMarket({ vegetable: selectedVeg, quantityKg: Number(profitForm.quantity) || 500, qualityGrade: profitForm.grade, state: st || null }).catch(() => null),
    ]).then(([pr, fc, an, rec]) => {
      setMarketPrices(pr);
      setForecast(fc);
      setAnalytics(an);
      setRecommendation(rec);
    });
  }, [selectedVeg, selectedState]);

  const handleCalculateProfit = async () => {
    const basePrice = recommendation?.recommendedMarket?.modalPricePerKg || marketPrices[0]?.modalPrice || 0;
    const transportCost = recommendation?.recommendedMarket?.estimatedTransportationCost || 0;
    const res = await marketService.calculateProfit({
      vegetable: selectedVeg,
      harvestQuantityKg: Number(profitForm.quantity) || 0,
      qualityGrade: profitForm.grade,
      currentMarketPrice: basePrice,
      transportationCost: transportCost,
      packagingCost: Number(profitForm.packaging) || 0,
      otherExpenses: Number(profitForm.other) || 0,
    }).catch(() => null);
    setProfitResult(res);
  };

  const stats = {
    total: batches.length,
    available: batches.filter((b) => b.status === 'Available').length,
    sold: batches.filter((b) => b.status === 'Purchased' || b.status === 'Completed').length,
    avgPrice: batches.length ? Math.round(batches.reduce((s, b) => s + b.predictedPrice, 0) / batches.length) : 0,
  };

  return (
    <FarmerLayout>
      <div className={styles.page}>
        <div className={styles.pageHead}>
          <div>
            <h1 className={styles.pageTitle}>Welcome back, {user?.name?.split(' ')[0]} 👋</h1>
            <p className={styles.pageSubtitle}>Manage your crop batches and track sales</p>
          </div>
          <Link to="/farmer/create-batch">
            <Button icon={<PlusCircle size={16} />}>New Batch</Button>
          </Link>
        </div>

        <div className={styles.statsGrid}>
          <StatCard title="Total Batches" value={loading ? '—' : stats.total} icon={<Package size={22} />} color="green" />
          <StatCard title="Available" value={loading ? '—' : stats.available} icon={<CheckCircle size={22} />} color="blue" />
          <StatCard title="Sold" value={loading ? '—' : stats.sold} icon={<TrendingUp size={22} />} color="amber" />
          <StatCard title="Avg. Price" value={loading ? '—' : `₹${stats.avgPrice}/kg`} icon={<Clock size={22} />} color="green" />
        </div>

        <div className={styles.section}>
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>Recent Batches</h2>
            <Link to="/farmer/batches"><Button variant="ghost" size="sm" icon={<ArrowRight size={14} />}>View All</Button></Link>
          </div>
          {loading ? (
            <div className={styles.loadingRows}>
              {[1,2,3].map((i) => <div key={i} className={styles.skeleton} />)}
            </div>
          ) : batches.length === 0 ? (
            <div className={styles.empty}>
              <Package size={40} />
              <p>No batches yet. <Link to="/farmer/create-batch" className={styles.link}>Create your first batch</Link></p>
            </div>
          ) : (
            <div className={styles.batchList}>
              {batches.map((b) => (
                <Link to={`/farmer/batch/${b.batchId}`} key={b.batchId} className={styles.batchRow}>
                  <div className={styles.batchImg}>
                    {b.imageUrl ? <img src={b.imageUrl} alt={b.cropType} /> : <span>🌾</span>}
                  </div>
                  <div className={styles.batchInfo}>
                    <p className={styles.batchId}>{b.batchId}</p>
                    <p className={styles.batchCrop}>{b.cropType} · {b.quantity} {b.unit}</p>
                  </div>
                  <GradeBadge grade={b.grade} />
                  <StatusBadge status={b.status} />
                  <p className={styles.batchPrice}>₹{b.predictedPrice}/kg</p>
                  <ArrowRight size={16} className={styles.rowArrow} />
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className={styles.section}>
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>Logistics & Pickups ({user?.location || 'Farm Location'})</h2>
          </div>
          {deliveries.length === 0 ? (
            <div className={styles.empty}><p>No active pickups assigned yet.</p></div>
          ) : (
            <div className={styles.batchList}>
              {deliveries.map((d) => (
                <div key={d.orderId} className={styles.batchRow}>
                  <div className={styles.batchInfo}>
                    <p className={styles.batchId}>{d.orderId} · Batch {d.batchId}</p>
                    <p className={styles.batchCrop}>Pickup: {d.pickupAddress} → {d.dropAddress}</p>
                  </div>
                  <StatusBadge status={d.deliveryStatus} />
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Market Intelligence, 7-Day Forecast & Profit Optimizer */}
        <div className={styles.section}>
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}><BarChart3 size={18} /> Market Intelligence & 7-Day Forecast</h2>
            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
              <select value={selectedVeg} onChange={(e) => setSelectedVeg(e.target.value)} style={{ padding: '0.4rem 0.6rem', borderRadius: '0.4rem', border: '1px solid #d1d5db' }}>
                {(vegetables.length > 0 ? vegetables : [{ cropName: 'Tomato' }, { cropName: 'Onion' }]).map((v) => (
                  <option key={v.cropName} value={v.cropName}>{v.cropName} ({v.recordCount ?? 0})</option>
                ))}
              </select>
              <select value={selectedState} onChange={(e) => setSelectedState(e.target.value)} style={{ padding: '0.4rem 0.6rem', borderRadius: '0.4rem', border: '1px solid #d1d5db' }}>
                <option value="Karnataka">Karnataka</option>
                <option value="All">All India</option>
              </select>
            </div>
          </div>

          {analytics?.priceStats?.highVolatilityAlert && (
            <div style={{ padding: '0.65rem 0.9rem', marginBottom: '0.75rem', borderRadius: '0.5rem', background: '#fef3c7', color: '#92400e', fontSize: '0.85rem' }}>
              Volatility Alert: {selectedVeg} price volatility is {analytics.priceStats.volatilityPct}% across {analytics.uniqueDays} recorded days.
            </div>
          )}

          {recommendation?.status === 'ok' && recommendation?.recommendedMarket && (
            <div style={{ padding: '0.85rem', marginBottom: '0.9rem', borderRadius: '0.5rem', background: '#ecfdf5', border: '1px solid #a7f3d0', fontSize: '0.875rem' }}>
              <strong>Best Market Recommendation:</strong> {recommendation.explanation}
            </div>
          )}

          {marketPrices.length > 0 ? (
            <div className={styles.batchList} style={{ marginBottom: '1rem' }}>
              {marketPrices.map((mp) => (
                <div key={`${mp.marketId}-${mp.priceDate}-${mp.source}`} className={styles.batchRow}>
                  <div className={styles.batchInfo}>
                    <p className={styles.batchId}>{mp.marketName} ({mp.district || mp.state})</p>
                    <p className={styles.batchCrop}>Date: {mp.priceDate} · Source: {mp.source}</p>
                  </div>
                  <span>Min ₹{mp.minPrice} / Max ₹{mp.maxPrice}</span>
                  <p className={styles.batchPrice}>₹{mp.modalPrice}/kg</p>
                </div>
              ))}
            </div>
          ) : (
            <p style={{ fontSize: '0.85rem', color: '#6b7280', marginBottom: '0.9rem' }}>No market price records imported for {selectedVeg} yet.</p>
          )}

          {forecast?.status === 'ok' ? (
            <div style={{ marginBottom: '1rem' }}>
              <p style={{ fontSize: '0.85rem', fontWeight: 600, marginBottom: '0.4rem' }}>
                7-Day Price Forecast ({forecast.selectedModel} v{forecast.modelVersion} · Latest: ₹{forecast.latestAvailablePrice}/kg on {forecast.latestPriceDate})
              </p>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(115px, 1fr))', gap: '0.5rem' }}>
                {forecast.forecast.map((f) => (
                  <div key={f.day} style={{ padding: '0.6rem', border: '1px solid #e5e7eb', borderRadius: '0.5rem', fontSize: '0.8rem', background: '#f9fafb' }}>
                    <div style={{ fontWeight: 600 }}>Day {f.day} ({f.predictionDate.slice(5)})</div>
                    <div style={{ fontSize: '1rem', fontWeight: 700, color: '#15803d' }}>₹{f.forecastPrice}/kg</div>
                    <div style={{ color: '#6b7280' }}>{f.trend}</div>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p style={{ fontSize: '0.85rem', color: '#6b7280', marginBottom: '0.9rem' }}>
              {forecast?.message || 'Insufficient historical price data for 7-day forecast.'}
            </p>
          )}

          <div style={{ padding: '0.9rem', border: '1px solid #e5e7eb', borderRadius: '0.5rem', background: '#f9fafb' }}>
            <p style={{ fontWeight: 600, margin: '0 0 0.6rem 0', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
              <Calculator size={16} /> Farmer Profit Calculator (Estimated)
            </p>
            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
              <input type="number" placeholder="Qty (kg)" value={profitForm.quantity} onChange={(e) => setProfitForm({ ...profitForm, quantity: e.target.value })} style={{ width: '100px', padding: '0.4rem', borderRadius: '0.4rem', border: '1px solid #d1d5db' }} />
              <select value={profitForm.grade} onChange={(e) => setProfitForm({ ...profitForm, grade: e.target.value })} style={{ padding: '0.4rem', borderRadius: '0.4rem', border: '1px solid #d1d5db' }}>
                <option value="A">Grade A (+15%)</option>
                <option value="B">Grade B (Base)</option>
                <option value="C">Grade C (-30%)</option>
              </select>
              <input type="number" placeholder="Packaging ₹" value={profitForm.packaging} onChange={(e) => setProfitForm({ ...profitForm, packaging: e.target.value })} style={{ width: '110px', padding: '0.4rem', borderRadius: '0.4rem', border: '1px solid #d1d5db' }} />
              <input type="number" placeholder="Other ₹" value={profitForm.other} onChange={(e) => setProfitForm({ ...profitForm, other: e.target.value })} style={{ width: '100px', padding: '0.4rem', borderRadius: '0.4rem', border: '1px solid #d1d5db' }} />
              <Button size="sm" onClick={handleCalculateProfit}>Calculate Profit</Button>
            </div>
            {profitResult && (
              <p style={{ margin: '0.6rem 0 0 0', fontSize: '0.85rem' }}>
                Gross: <strong>₹{profitResult.grossRevenue}</strong> · Transport: ₹{profitResult.transportationCost} · Est. Net Profit: <strong>₹{profitResult.estimatedProfit}</strong> (₹{profitResult.estimatedProfitPerKg}/kg) — <em>{profitResult.disclaimer}</em>
              </p>
            )}
          </div>
        </div>
      </div>
    </FarmerLayout>
  );
};

export default FarmerDashboard;
