import api from './api';

export const marketService = {
  getVegetables: async () => (await api.get('/api/market/vegetables')).data.vegetables || [],
  getMarkets: async (params = {}) => (await api.get('/api/market/markets', { params })).data.markets || [],
  getPrices: async (params = {}) => (await api.get('/api/market/prices', { params })).data.prices || [],
  getHistory: async (params = {}) => (await api.get('/api/market/history', { params })).data.history || [],
  getForecast: async (vegetable, state = 'Karnataka') => (await api.get(`/api/forecast/${encodeURIComponent(vegetable)}`, { params: { state } })).data,
  getAnalytics: async (vegetable, state = 'Karnataka') => (await api.get('/api/market/analytics', { params: { vegetable, state } })).data,
  getDataStatus: async () => (await api.get('/api/market/data-status')).data,
  recommendMarket: async (payload) => (await api.post('/api/market/recommend', payload)).data,
  calculateProfit: async (payload) => (await api.post('/api/farmer/profit-calculator', payload)).data,
};
