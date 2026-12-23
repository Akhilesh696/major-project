import api from './api';

export const deliveryService = {
  saveFarmerLocation: async (payload) => (await api.post('/api/locations/farmer', payload)).data,
  saveBuyerLocation: async (payload) => (await api.post('/api/locations/buyer', payload)).data,
  getUserLocations: async (userId) => (await api.get(`/api/locations/${userId}`)).data,

  getMapsStatus: async () => (await api.get('/api/maps/status')).data,
  calculateRoute: async (payload) => (await api.post('/api/maps/route', payload)).data,
  getNearbyMarkets: async (lat, lng) => (await api.get('/api/maps/markets', { params: { lat, lng } })).data,

  registerTransporter: async (payload) => (await api.post('/api/delivery/transporter/register', payload)).data,
  updateAvailability: async (availability) => (await api.put('/api/delivery/transporter/availability', { availability })).data,
  getTransporters: async () => (await api.get('/api/delivery/transporters')).data,

  assignDelivery: async (payload) => (await api.post('/api/delivery/assign', payload)).data,
  listDeliveries: async () => (await api.get('/api/delivery')).data.deliveries || [],
  getDelivery: async (orderId) => (await api.get(`/api/delivery/${orderId}`)).data,
  updateStatus: async (orderId, status, notes = '') => (await api.put(`/api/delivery/${orderId}/status`, { status, notes })).data,
  pushGpsLocation: async (orderId, payload) => (await api.post(`/api/delivery/${orderId}/location`, payload)).data,
  getTracking: async (orderId) => (await api.get(`/api/delivery/${orderId}/tracking`)).data,
  getNotifications: async () => (await api.get('/api/delivery/notifications/me')).data.notifications || [],
};
