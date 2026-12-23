import api from './api';

export const blockchainService = {
  store: async (batchData) => {
    const { data } = await api.post('/api/blockchain/store', batchData);
    return data;
  },

  register: async (batchData) => {
    const { data } = await api.post('/api/blockchain/register', batchData);
    return data;
  },

  verify: async (batchId) => {
    const { data } = await api.get(`/api/blockchain/verify/${batchId}`);
    return data;
  },

  getBatch: async (batchId) => {
    const { data } = await api.get(`/api/blockchain/batch/${batchId}`);
    return data;
  },

  getTransaction: async (txHash) => {
    const { data } = await api.get(`/api/blockchain/transaction/${txHash}`);
    return data;
  },

  getInfo: async () => {
    const { data } = await api.get('/api/blockchain/info');
    return data;
  },

  getStatus: async () => {
    const { data } = await api.get('/api/blockchain/status');
    return data;
  },
};
