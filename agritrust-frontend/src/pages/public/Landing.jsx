import { Link } from 'react-router-dom';
import PublicLayout from '../../layouts/PublicLayout';
import Button from '../../components/common/Button';
import { Leaf, Shield, Cpu, Globe, ArrowRight, CheckCircle, Star } from 'lucide-react';
import styles from './Landing.module.css';

const features = [
  { icon: <Cpu size={28} />, title: 'ML Quality Grading', desc: 'AI-powered crop quality analysis with Grade A/B/C classification and confidence scoring.' },
  { icon: <Globe size={28} />, title: 'IPFS Storage', desc: 'Crop images stored on decentralized IPFS — tamper-proof and permanently accessible.' },
  { icon: <Shield size={28} />, title: 'Blockchain Records', desc: 'Every batch immutably recorded on blockchain for full transparency and trust.' },
  { icon: <Star size={28} />, title: 'Price Prediction', desc: 'ML-driven price prediction helps farmers get fair market value for their produce.' },
];

const steps = [
  { step: '01', title: 'Farmer Creates Batch', desc: 'Upload crop image, enter details. ML grades quality instantly.' },
  { step: '02', title: 'Stored on Blockchain', desc: 'Batch data and IPFS hash recorded immutably on-chain.' },
  { step: '03', title: 'Buyer Discovers & Verifies', desc: 'Browse marketplace, scan QR, verify blockchain authenticity.' },
  { step: '04', title: 'Secure Payment', desc: 'Pay via Razorpay. Transaction recorded. Supply chain complete.' },
];

const Landing = () => (
  <PublicLayout>
    {/* Hero */}
    <section className={styles.hero}>
      <div className={styles.heroContent}>
        <div className={styles.heroBadge}><Leaf size={14} /> Decentralized Agri Supply Chain</div>
        <h1 className={styles.heroTitle}>
          Trust Every Crop.<br />
          <span className={styles.heroAccent}>From Farm to Table.</span>
        </h1>
        <p className={styles.heroDesc}>
          AgriTrust ML connects farmers and buyers through AI-powered quality grading,
          blockchain transparency, and decentralized storage — ensuring fair prices and verified produce.
        </p>
        <div className={styles.heroCta}>
          <Link to="/register"><Button size="lg" icon={<ArrowRight size={18} />}>Get Started Free</Button></Link>
          <Link to="/marketplace"><Button size="lg" variant="outline">Browse Marketplace</Button></Link>
        </div>
        <div className={styles.heroStats}>
          <div className={styles.heroStat}><strong>500+</strong><span>Verified Batches</span></div>
          <div className={styles.heroStatDivider} />
          <div className={styles.heroStat}><strong>120+</strong><span>Active Farmers</span></div>
          <div className={styles.heroStatDivider} />
          <div className={styles.heroStat}><strong>98%</strong><span>ML Accuracy</span></div>
        </div>
      </div>
      <div className={styles.heroVisual}>
        <div className={styles.heroCard}>
          <div className={styles.heroCardImg}>🌾</div>
          <div className={styles.heroCardBody}>
            <p className={styles.heroCardBatch}>TOM-2026-001 · Tomato</p>
            <div className={styles.heroCardGrade}><span className={styles.gradeA}>Grade A</span><span className={styles.conf}>94% Confidence</span></div>
            <p className={styles.heroCardPrice}>₹30 / kg</p>
            <div className={styles.heroCardTags}>
              <span>✓ IPFS Stored</span>
              <span>✓ Blockchain Verified</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    {/* Features */}
    <section className={styles.section}>
      <div className="container">
        <div className={styles.sectionHead}>
          <h2 className={styles.sectionTitle}>Why AgriTrust ML?</h2>
          <p className={styles.sectionDesc}>Built on cutting-edge technology to bring transparency and fairness to agricultural trade.</p>
        </div>
        <div className={styles.featuresGrid}>
          {features.map((f) => (
            <div key={f.title} className={styles.featureCard}>
              <div className={styles.featureIcon}>{f.icon}</div>
              <h3 className={styles.featureTitle}>{f.title}</h3>
              <p className={styles.featureDesc}>{f.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </section>

    {/* How it works */}
    <section className={`${styles.section} ${styles.sectionAlt}`}>
      <div className="container">
        <div className={styles.sectionHead}>
          <h2 className={styles.sectionTitle}>How It Works</h2>
          <p className={styles.sectionDesc}>Four simple steps from harvest to verified purchase.</p>
        </div>
        <div className={styles.stepsGrid}>
          {steps.map((s, i) => (
            <div key={s.step} className={styles.stepCard}>
              <div className={styles.stepNum}>{s.step}</div>
              <h3 className={styles.stepTitle}>{s.title}</h3>
              <p className={styles.stepDesc}>{s.desc}</p>
              {i < steps.length - 1 && <div className={styles.stepArrow}><ArrowRight size={20} /></div>}
            </div>
          ))}
        </div>
      </div>
    </section>

    {/* CTA */}
    <section className={styles.ctaSection}>
      <div className="container">
        <div className={styles.ctaBox}>
          <h2 className={styles.ctaTitle}>Ready to Transform Agricultural Trade?</h2>
          <p className={styles.ctaDesc}>Join farmers and buyers already using AgriTrust ML for transparent, fair, and verified crop trading.</p>
          <div className={styles.ctaBtns}>
            <Link to="/register?role=farmer"><Button size="lg" variant="white">I'm a Farmer</Button></Link>
            <Link to="/register?role=buyer"><Button size="lg" variant="outline" className={styles.ctaOutline}>I'm a Buyer</Button></Link>
          </div>
        </div>
      </div>
    </section>
  </PublicLayout>
);

export default Landing;
