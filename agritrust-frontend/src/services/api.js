import axios from 'axios';

// In dev mode, use relative URL so Vite proxy forwards /api/* to http://127.0.0.1:8000.
// In production/preview, use VITE_API_URL from environment configuration.
const api = axios.create({
  baseURL: import.meta.env.DEV ? '' : (import.meta.env.VITE_API_URL || ''),
  timeout: 30000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('agritrust_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;

  // Let axios set Content-Type automatically
  // For FormData it sets multipart/form-data with boundary
  // For plain objects it sets application/json
  if (!(config.data instanceof FormData)) {
    config.headers['Content-Type'] = 'application/json';
  }

  return config;
});

api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('agritrust_token');
      localStorage.removeItem('agritrust_user');
      const path = window.location.pathname;
      if (!path.startsWith('/login') && !path.startsWith('/register')) {
        window.location.href = '/login';
      }
    }
    return Promise.reject(err);
  }
);

export default api;
