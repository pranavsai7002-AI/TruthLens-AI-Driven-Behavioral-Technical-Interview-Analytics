import React, { createContext, useContext, useState, useEffect, useCallback, useMemo } from 'react';
import { authAPI, formatApiError } from '../services/api';
import { STORAGE_KEY_USER } from '../config/env';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Restore and verify session on mount
  useEffect(() => {
    let active = true;
    const init = async () => {
      const stored = localStorage.getItem(STORAGE_KEY_USER);
      if (!stored) {
        if (active) setLoading(false);
        return;
      }
      try {
        const parsed = JSON.parse(stored);
        if (!parsed?.token) {
          localStorage.removeItem(STORAGE_KEY_USER);
          if (active) setLoading(false);
          return;
        }
        // Restore cached user immediately so page refreshes never stall during Render cold starts,
        // then verify token asynchronously against /api/auth/me.
        if (active) {
          setUser(parsed);
          setLoading(false);
        }
        const verifiedProfile = await authAPI.me();
        const synced = {
          ...parsed,
          ...verifiedProfile,
          token: parsed.token,
          refreshToken: parsed.refreshToken,
        };
        localStorage.setItem(STORAGE_KEY_USER, JSON.stringify(synced));
        if (active) setUser(synced);
      } catch (err) {
        const status = err?.response?.status;
        if (status === 401 || status === 403) {
          localStorage.removeItem(STORAGE_KEY_USER);
          if (active) setUser(null);
        }
      } finally {
        if (active) setLoading(false);
      }
    };
    init();

    const onExpired = () => {
      localStorage.removeItem(STORAGE_KEY_USER);
      setUser(null);
    };
    window.addEventListener('truthlens:session-expired', onExpired);
    return () => {
      active = false;
      window.removeEventListener('truthlens:session-expired', onExpired);
    };
  }, []);

  const login = useCallback(async (email, password, selectedRole) => {
    setLoading(true);
    setError(null);
    try {
      const userData = await authAPI.login({ email, password });
      // Never override authoritative backend role with client-side selection
      if (selectedRole && userData.role && userData.role !== selectedRole) {
        // Still allow login using their real DB role, or warn?
        // Using the authoritative DB role ensures candidates cannot escalate into interviewer dashboards.
      }
      setUser(userData);
      localStorage.setItem(STORAGE_KEY_USER, JSON.stringify(userData));
      return userData;
    } catch (err) {
      const msg = formatApiError(err, 'Invalid email or password.');
      setError(msg);
      throw new Error(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  const signup = useCallback(async ({ name, email, password, role, company }) => {
    setLoading(true);
    setError(null);
    try {
      if (!name?.trim()) throw new Error('Full name is required.');
      if (!email?.trim()) throw new Error('Email is required.');
      if (!password || password.length < 6) throw new Error('Password must be at least 6 characters.');

      const userData = await authAPI.signup({ name, email, password, role, company });
      setUser(userData);
      localStorage.setItem(STORAGE_KEY_USER, JSON.stringify(userData));
      return userData;
    } catch (err) {
      const msg = formatApiError(err, 'Signup failed.');
      setError(msg);
      throw new Error(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  const faceLogin = useCallback(async (image) => {
    setLoading(true);
    setError(null);
    try {
      const userData = await authAPI.faceLogin({ image });
      setUser(userData);
      localStorage.setItem(STORAGE_KEY_USER, JSON.stringify(userData));
      return userData;
    } catch (err) {
      const msg = formatApiError(err, 'Face login failed.');
      setError(msg);
      throw new Error(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  const faceSignup = useCallback(async ({ name, email, role, image, company }) => {
    setLoading(true);
    setError(null);
    try {
      if (!name?.trim()) throw new Error('Full name is required.');
      if (!email?.trim()) throw new Error('Email is required.');
      const userData = await authAPI.faceSignup({ name, email, role, image, company });
      setUser(userData);
      localStorage.setItem(STORAGE_KEY_USER, JSON.stringify(userData));
      return userData;
    } catch (err) {
      const msg = formatApiError(err, 'Face signup failed.');
      setError(msg);
      throw new Error(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  const logout = useCallback(async () => {
    await authAPI.logout();
    setUser(null);
    localStorage.removeItem(STORAGE_KEY_USER);
  }, []);

  const updateProfile = useCallback((updates) => {
    setUser((prev) => {
      if (!prev) return prev;
      // Never allow client-side role elevation
      const { role: _ignoredRole, ...safeUpdates } = updates || {};
      const updated = { ...prev, ...safeUpdates };
      localStorage.setItem(STORAGE_KEY_USER, JSON.stringify(updated));
      return updated;
    });
  }, []);

  const value = useMemo(
    () => ({
      user,
      loading,
      error,
      isAuthenticated: !!user,
      isInterviewer: user?.role === 'interviewer',
      isCandidate: user?.role === 'candidate',
      login,
      faceLogin,
      signup,
      faceSignup,
      logout,
      updateProfile,
      clearError: () => setError(null),
    }),
    [user, loading, error, login, faceLogin, signup, faceSignup, logout, updateProfile]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
