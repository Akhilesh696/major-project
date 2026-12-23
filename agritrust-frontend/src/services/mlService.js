import api from './api';

const USE_MOCK = import.meta.env.VITE_USE_MOCK !== 'false';
const delay = (ms) => new Promise((r) => setTimeout(r, ms));

const gradeMap = { Tomato: 'A', Potato: 'B', Onion: 'A', Rice: 'A', Wheat: 'B', Mango: 'A', Corn: 'B' };
const priceMap = { Tomato: 30, Potato: 18, Onion: 25, Rice: 45, Wheat: 22, Mango: 80, Corn: 15 };

export const mlService = {
  getCrops: async () => {
    const { data } = await api.get('/api/ml/crops');
    return data.crops || [];
  },

  getPredictions: async (params = {}) => {
    const { data } = await api.get('/api/ml/predictions', { params });
    return data.predictions || [];
  },

  analyze: async (imageFile, cropType, modelName = null) => {
    if (USE_MOCK) {
      await delay(3000); // simulate ML processing time
      const grade = gradeMap[cropType] || 'B';
      const confidence = Math.floor(Math.random() * 15) + 82; // 82–96
      const predictedPrice = priceMap[cropType] || 20;
      return { grade, confidence, predictedPrice, cropType, analysisId: `ML-${Date.now()}` };
    }
    const formData = new FormData();
    formData.append('image', imageFile);
    formData.append('cropType', cropType);
    if (modelName) formData.append('modelName', modelName);
    const { data } = await api.post('/api/ml/analyze', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  },

  getPerformance: async () => (await api.get('/api/ml/performance')).data,
  predictPrice: async (payload) => {
    const fd = new FormData();
    Object.entries(payload || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null) fd.append(k, v);
    });
    return (await api.post('/api/ml/price-predict', fd)).data;
  },
  getExtendedForecast: async (veg, horizonDays = 30, state = 'Karnataka') =>
    (await api.get(`/api/ml/forecast-extended/${encodeURIComponent(veg)}`, { params: { horizonDays, state } })).data,
  getDemand: async (veg, state = 'Karnataka') =>
    (await api.get(`/api/ml/demand/${encodeURIComponent(veg)}`, { params: { state } })).data,
  recommendCrops: async (state = 'Karnataka', limit = 5) =>
    (await api.get('/api/ml/recommend-crops', { params: { state, limit } })).data,
  getAnomalies: async () => (await api.get('/api/ml/anomalies')).data,
  getMonitoring: async (crop = 'Tomato', state = 'Karnataka') =>
    (await api.get('/api/ml/monitoring', { params: { crop, state } })).data,
};
