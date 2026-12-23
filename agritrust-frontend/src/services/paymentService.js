import api from './api';
import { mockOrders } from '../utils/mockData';

const USE_MOCK = import.meta.env.VITE_USE_MOCK !== 'false';
const USE_MOCK_ORDERS = import.meta.env.VITE_USE_MOCK_ORDERS !== undefined
  ? import.meta.env.VITE_USE_MOCK_ORDERS === 'true'
  : USE_MOCK;
const delay = (ms) => new Promise((r) => setTimeout(r, ms));

export const paymentService = {
  // amount kept for mock compat; quantity is 3rd arg used by real API
  createOrder: async (batchId, amount, quantity) => {
    if (USE_MOCK_ORDERS) {
      await delay(800);
      return { orderId: `ORD-${Date.now()}`, amount, currency: 'INR', razorpayOrderId: `order_mock_${Date.now()}` };
    }
    // Real backend reads price from DB — only batchId + quantity sent
    const qty = quantity !== undefined ? quantity : amount;
    const { data } = await api.post('/api/orders', { batchId, quantity: qty });
    return data;
  },

  // Initiate Razorpay / simulation payment session
  initiatePayment: async (orderId) => {
    if (USE_MOCK_ORDERS) {
      await delay(400);
      return { razorpay_order_id: `order_sim_${Date.now()}`, mode: 'simulation', key_id: 'rzp_test_simulation' };
    }
    const { data } = await api.post(`/api/orders/${orderId}/initiate-payment`);
    return data;
  },

  // Verify payment (simulation or real Razorpay)
  verifyPayment: async (orderId, razorpayData) => {
    if (USE_MOCK_ORDERS) {
      await delay(600);
      return { success: true, orderId, status: 'Completed' };
    }
    const { data } = await api.post(`/api/orders/${orderId}/verify-payment`, razorpayData);
    return data;
  },

  confirmOrder: async (orderId) => {
    if (USE_MOCK_ORDERS) {
      await delay(800);
      return { success: true, orderId, status: 'Completed' };
    }
    const { data } = await api.put(`/api/orders/${orderId}/confirm`);
    return data;
  },

  verify: async (paymentData) => {
    if (USE_MOCK_ORDERS) {
      await delay(1200);
      return { success: true, paymentId: `pay_mock_${Date.now()}`, orderId: paymentData?.orderId, status: 'Completed' };
    }
    if (paymentData?.orderId) {
      const { data } = await api.put(`/api/orders/${paymentData.orderId}/confirm`);
      return { success: true, ...data };
    }
    const { data } = await api.post('/api/payment/verify', paymentData);
    return data;
  },

  getOrders: async () => {
    if (USE_MOCK_ORDERS) {
      await delay(500);
      return mockOrders;
    }
    // Real API returns { orders: [...], total: N } — extract the array
    const { data } = await api.get('/api/orders');
    return Array.isArray(data) ? data : (data.orders ?? []);
  },

  createPaymentOrder: async (batchId, quantity) => {
    const { data } = await api.post('/api/payments/create-order', { batchId, quantity });
    return data;
  },

  verifyRazorpayPayment: async (payload) => {
    const { data } = await api.post('/api/payments/verify', payload);
    return data;
  },

  getPaymentHistory: async () => {
    const { data } = await api.get('/api/payments');
    return data.payments ?? [];
  },

  getPaymentsByOrder: async (orderId) => {
    const { data } = await api.get(`/api/payments/order/${orderId}`);
    return data.payments ?? [];
  },

  initiateRazorpay: (options) => {
    // Razorpay SDK must be loaded via script tag
    if (typeof window.Razorpay === 'undefined') {
      throw new Error('Razorpay SDK not loaded. Add script to index.html when going live.');
    }
    const rzp = new window.Razorpay(options);
    rzp.open();
  },
};

