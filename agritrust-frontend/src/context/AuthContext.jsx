import { createContext, useContext, useState, useEffect } from 'react';
import { authService } from '../services/authService';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const initAuth = async () => {
      const stored = authService.getCurrentUser();
      const token = localStorage.getItem('agritrust_token');
      if (stored && token) {
        setUser(stored);
        try {
          const freshUser = await authService.verifySession();
          if (active && freshUser) {
            localStorage.setItem('agritrust_user', JSON.stringify(freshUser));
            setUser(freshUser);
          }
        } catch (err) {
          if (active && (err?.response?.status === 401 || err?.response?.status === 403)) {
            authService.logout();
            setUser(null);
          }
        }
      }
      if (active) setLoading(false);
    };
    initAuth();
    return () => { active = false; };
  }, []);

  const login = async (email, password) => {
    const { user: u, token } = await authService.login(email, password);
    localStorage.setItem('agritrust_token', token);
    localStorage.setItem('agritrust_user', JSON.stringify(u));
    setUser(u);
    return u;
  };

  const register = async (data) => {
    const { user: u, token } = await authService.register(data);
    localStorage.setItem('agritrust_token', token);
    localStorage.setItem('agritrust_user', JSON.stringify(u));
    setUser(u);
    return u;
  };

  const logout = () => {
    authService.logout();
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, isAuthenticated: !!user }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
};
