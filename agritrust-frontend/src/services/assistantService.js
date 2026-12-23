import api from './api';

export const assistantService = {
  getLanguages: async () => (await api.get('/api/assistant/languages')).data.languages || [],
  chat: async (payload) => (await api.post('/api/assistant/chat', payload)).data,
  getHistory: async (limit = 15) => (await api.get('/api/assistant/history', { params: { limit } })).data.history || [],
};
