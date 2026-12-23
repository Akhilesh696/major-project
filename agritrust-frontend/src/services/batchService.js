import api from './api';
import { mockBatches, mockTraceability } from '../utils/mockData';

// Batch service uses real API when VITE_USE_MOCK=false AND backend is running.
// Falls back to mock data if backend is unreachable.
const USE_MOCK = import.meta.env.VITE_USE_MOCK !== 'false';
const delay = (ms) => new Promise((r) => setTimeout(r, ms));

export const batchService = {
  getAll: async (filters = {}) => {
    if (USE_MOCK) {
      await delay(600);
      let batches = [...mockBatches];
      if (filters.status)   batches = batches.filter((b) => b.status === filters.status);
      if (filters.cropType) batches = batches.filter((b) => b.cropType.toLowerCase().includes(filters.cropType.toLowerCase()));
      if (filters.grade)    batches = batches.filter((b) => b.grade === filters.grade);
      if (filters.search)   batches = batches.filter((b) =>
        b.cropType.toLowerCase().includes(filters.search.toLowerCase()) ||
        b.location?.toLowerCase().includes(filters.search.toLowerCase()) ||
        b.farmerName?.toLowerCase().includes(filters.search.toLowerCase())
      );
      return batches;
    }
    try {
      const { data } = await api.get('/api/batches', { params: filters });
      // New paginated response: { batches, total, page, pages }
      // Backward-compat: if response is an array (old format), return as-is
      return Array.isArray(data) ? data : (data.batches ?? data);
    } catch (err) {
      if (!err.response) {
        console.warn('[batchService] Backend unreachable, using mock data');
        return [...mockBatches];
      }
      throw err;
    }
  },

  getById: async (batchId) => {
    if (USE_MOCK) {
      await delay(400);
      const batch = mockBatches.find((b) => b.batchId === batchId);
      if (!batch) throw new Error('Batch not found');
      return batch;
    }
    try {
      const { data } = await api.get(`/api/batches/${batchId}`);
      return data;
    } catch (err) {
      if (!err.response) {
        const batch = mockBatches.find((b) => b.batchId === batchId);
        if (batch) return batch;
      }
      throw err;
    }
  },

  getByFarmer: async (farmerEmail) => {
    if (USE_MOCK) {
      await delay(500);
      return mockBatches;
    }
    try {
      const { data } = await api.get('/api/batches', { params: { farmerEmail } });
      return data;
    } catch (err) {
      if (!err.response) return [...mockBatches];
      throw err;
    }
  },

  /**
   * Create a new batch — sends multipart/form-data so the image file is
   * uploaded to the FastAPI backend and saved to disk.
   * Farmer identity is derived from JWT token on backend.
   */
  create: async (batchData, imageFile = null) => {
    if (USE_MOCK) {
      await delay(1200);
      const prefix = batchData.cropType.substring(0, 3).toUpperCase();
      const batchId = `${prefix}-2026-${String(Date.now()).slice(-3)}`;
      return {
        batchId,
        ...batchData,
        status: 'Processing',
        createdAt: new Date().toISOString(),
        imageUrl: imageFile ? URL.createObjectURL(imageFile) : null,
        grade: null,
        confidence: null,
        predictedPrice: null,
        ipfsHash: null,
        blockchainTxHash: null,
        qrCodeUrl: `/verify/${batchId}`,
      };
    }

    const formData = new FormData();
    formData.append('cropType', batchData.cropType);
    formData.append('quantity', String(batchData.quantity));
    formData.append('unit', batchData.unit || 'kg');
    formData.append('harvestDate', batchData.harvestDate);
    formData.append('location', batchData.location);
    // Do NOT send farmerName/farmerEmail - backend derives from JWT token
    if (imageFile) formData.append('image', imageFile);

    // Do NOT set Content-Type manually — axios auto-sets multipart/form-data with boundary
    const { data } = await api.post('/api/batches', formData);
    return data;
  },

  getTraceability: async (batchId) => {
    if (USE_MOCK) {
      await delay(500);
      return mockTraceability[batchId] || [];
    }
    try {
      const { data } = await api.get(`/api/batches/${batchId}/traceability`);
      return data;
    } catch (err) {
      if (!err.response) return mockTraceability[batchId] || [];
      throw err;
    }
  },

  verify: async (batchId) => {
    if (USE_MOCK) {
      await delay(800);
      const batch = mockBatches.find((b) => b.batchId === batchId);
      if (!batch) throw new Error('Batch not found');
      return { ...batch, verified: true, blockchainConfirmed: true };
    }
    try {
      const { data } = await api.get(`/api/batches/${batchId}`);
      return { ...data, verified: true, blockchainConfirmed: !!data.blockchainTxHash };
    } catch (err) {
      if (!err.response) {
        const batch = mockBatches.find((b) => b.batchId === batchId);
        if (batch) return { ...batch, verified: true, blockchainConfirmed: true };
      }
      throw err;
    }
  },
};
