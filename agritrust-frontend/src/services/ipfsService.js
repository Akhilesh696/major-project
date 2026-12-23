import api from './api';

const USE_MOCK = import.meta.env.VITE_USE_MOCK !== 'false';
const USE_MOCK_IPFS = import.meta.env.VITE_USE_MOCK_IPFS !== undefined
  ? import.meta.env.VITE_USE_MOCK_IPFS === 'true'
  : USE_MOCK;

export const ipfsService = {
  upload: async (file, batchId = null, onProgress = null) => {
    if (USE_MOCK_IPFS) {
      throw new Error('Mock IPFS is disabled; set VITE_USE_MOCK=false to upload via backend Pinata API.');
    }
    const formData = new FormData();
    formData.append('file', file);
    if (batchId) formData.append('batchId', batchId);

    const { data } = await api.post('/api/ipfs/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (evt) => {
        if (onProgress && evt.total) {
          onProgress(Math.round((evt.loaded * 100) / evt.total));
        }
      },
    });
    return data;
  },

  getStatus: async () => {
    const { data } = await api.get('/api/ipfs/status');
    return data;
  },

  verifyBatch: async (batchId) => {
    const { data } = await api.get(`/api/ipfs/verify/${batchId}`);
    return data;
  },

  getUrl: (hash) => `https://gateway.pinata.cloud/ipfs/${hash}`,
  getBackendUrl: (hash) => `/api/ipfs/${hash}`,
};
