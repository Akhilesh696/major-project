import api from './api';

// Real backend authentication using FastAPI /api/auth endpoints
// Set VITE_MOCK_AUTH=false in .env to enable real auth
const USE_MOCK_AUTH = import.meta.env.VITE_MOCK_AUTH === 'true';

// Mock data (kept for fallback only)
import { mockUsers } from '../utils/mockData';

const delay = (ms) => new Promise((r) => setTimeout(r, ms));

const mockLogin = async (email, password) => {
  await delay(700);
  const user = mockUsers.find((u) => u.email === email);
  if (!user || password !== 'password123') throw new Error('Invalid email or password');
  const token = `mock_token_${user.role}_${Date.now()}`;
  return { user, token };
};

const mockRegister = async (data) => {
  await delay(900);
  const exists = mockUsers.find((u) => u.email === data.email);
  if (exists) throw new Error('Email already registered');
  const newUser = {
    id: Date.now(),
    name: data.name,
    email: data.email,
    role: data.role,
    location: data.location || '',
    status: 'active',
    joinDate: new Date().toISOString().split('T')[0],
  };
  return { user: newUser, token: `mock_token_${data.role}_${Date.now()}` };
};

const extractErrorMessage = (err, fallback) => {
  const detail = err?.response?.data?.detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => d?.msg || String(d)).join(', ') || fallback;
  }
  if (typeof detail === 'string' && detail.trim()) {
    return detail;
  }
  return err?.message || fallback;
};

export const authService = {
  login: async (email, password) => {
    if (USE_MOCK_AUTH) return mockLogin(email, password);
    try {
      const { data } = await api.post('/api/auth/login', {
        email: (email || '').trim().toLowerCase(),
        password,
      });
      return data;
    } catch (err) {
      throw new Error(extractErrorMessage(err, 'Invalid email or password'));
    }
  },

  register: async (userData) => {
    if (USE_MOCK_AUTH) return mockRegister(userData);
    try {
      const { data } = await api.post('/api/auth/register', {
        ...userData,
        name: (userData.name || '').trim(),
        email: (userData.email || '').trim().toLowerCase(),
        location: (userData.location || '').trim(),
      });
      return data;
    } catch (err) {
      throw new Error(extractErrorMessage(err, 'Registration failed'));
    }
  },

  verifySession: async () => {
    if (USE_MOCK_AUTH) return authService.getCurrentUser();
    const { data } = await api.get('/api/auth/me');
    return data;
  },

  logout: () => {
    localStorage.removeItem('agritrust_token');
    localStorage.removeItem('agritrust_user');
  },

  getCurrentUser: () => {
    try {
      return JSON.parse(localStorage.getItem('agritrust_user'));
    } catch {
      return null;
    }
  },
};
