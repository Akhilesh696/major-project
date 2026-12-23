import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import { AuthProvider } from './context/AuthContext';
import ProtectedRoute from './routes/ProtectedRoute';
import AssistantWidget from './components/common/AssistantWidget';

// Public pages
import Landing from './pages/public/Landing';
import Login from './pages/public/Login';
import Register from './pages/public/Register';
import VerifyBatch from './pages/public/VerifyBatch';
import ForgotPassword from './pages/public/ForgotPassword';

// Farmer pages
import FarmerDashboard from './pages/farmer/FarmerDashboard';
import CreateBatch from './pages/farmer/CreateBatch';
import MyBatches from './pages/farmer/MyBatches';
import BatchDetail from './pages/farmer/BatchDetail';
import Traceability from './pages/farmer/Traceability';

// Buyer pages
import BuyerDashboard from './pages/buyer/BuyerDashboard';
import Marketplace from './pages/buyer/Marketplace';
import BuyerBatchDetail from './pages/buyer/BuyerBatchDetail';
import Checkout from './pages/buyer/Checkout';
import PurchaseHistory from './pages/buyer/PurchaseHistory';
import BuyerVerify from './pages/buyer/BuyerVerify';
import BuyerTraceability from './pages/buyer/BuyerTraceability';

// Admin pages
import AdminDashboard from './pages/admin/AdminDashboard';
import UserManagement from './pages/admin/UserManagement';
import BatchManagement from './pages/admin/BatchManagement';
import Transactions from './pages/admin/Transactions';
import BlockchainMonitor from './pages/admin/BlockchainMonitor';

// Transporter pages
import TransporterDashboard from './pages/transporter/TransporterDashboard';

const App = () => (
  <BrowserRouter>
    <AuthProvider>
      <Toaster position="top-right" toastOptions={{ duration: 3500, style: { fontFamily: 'Inter, sans-serif', fontSize: '0.9rem' } }} />
      <Routes>
        {/* Public */}
        <Route path="/" element={<Landing />} />
        <Route path="/marketplace" element={<Marketplace publicView />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/verify" element={<VerifyBatch />} />
        <Route path="/verify/:batchId" element={<VerifyBatch />} />

        {/* Farmer */}
        <Route path="/farmer/dashboard" element={<ProtectedRoute role="farmer"><FarmerDashboard /></ProtectedRoute>} />
        <Route path="/farmer/create-batch" element={<ProtectedRoute role="farmer"><CreateBatch /></ProtectedRoute>} />
        <Route path="/farmer/batches" element={<ProtectedRoute role="farmer"><MyBatches /></ProtectedRoute>} />
        <Route path="/farmer/batch/:batchId" element={<ProtectedRoute role="farmer"><BatchDetail /></ProtectedRoute>} />
        <Route path="/farmer/traceability" element={<ProtectedRoute role="farmer"><Traceability /></ProtectedRoute>} />

        {/* Buyer */}
        <Route path="/buyer/dashboard" element={<ProtectedRoute role="buyer"><BuyerDashboard /></ProtectedRoute>} />
        <Route path="/buyer/marketplace" element={<ProtectedRoute role="buyer"><Marketplace /></ProtectedRoute>} />
        <Route path="/buyer/batch/:batchId" element={<ProtectedRoute role="buyer"><BuyerBatchDetail /></ProtectedRoute>} />
        <Route path="/buyer/checkout/:batchId" element={<ProtectedRoute role="buyer"><Checkout /></ProtectedRoute>} />
        <Route path="/buyer/orders" element={<ProtectedRoute role="buyer"><PurchaseHistory /></ProtectedRoute>} />
        <Route path="/buyer/verify" element={<ProtectedRoute role="buyer"><BuyerVerify /></ProtectedRoute>} />
        <Route path="/buyer/traceability" element={<ProtectedRoute role="buyer"><BuyerTraceability /></ProtectedRoute>} />

        {/* Admin */}
        <Route path="/admin/dashboard" element={<ProtectedRoute role="admin"><AdminDashboard /></ProtectedRoute>} />
        <Route path="/admin/users" element={<ProtectedRoute role="admin"><UserManagement /></ProtectedRoute>} />
        <Route path="/admin/batches" element={<ProtectedRoute role="admin"><BatchManagement /></ProtectedRoute>} />
        <Route path="/admin/transactions" element={<ProtectedRoute role="admin"><Transactions /></ProtectedRoute>} />
        <Route path="/admin/blockchain" element={<ProtectedRoute role="admin"><BlockchainMonitor /></ProtectedRoute>} />

        {/* Transporter */}
        <Route path="/transporter/dashboard" element={<ProtectedRoute role="transporter"><TransporterDashboard /></ProtectedRoute>} />

        {/* Fallback */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <AssistantWidget />
    </AuthProvider>
  </BrowserRouter>
);

export default App;
