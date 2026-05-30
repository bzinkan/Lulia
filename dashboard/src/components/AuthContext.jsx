'use client';
import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { apiFetch, getAuthToken, clearAuthToken } from '@/lib/api';

/**
 * Single source of teacher identity for the whole app.
 *
 * On mount (and whenever `refresh()` is called) it reads the JWT from
 * localStorage and, if present, hydrates the current teacher from
 * GET /api/v1/auth/me. This replaces the old hardcoded dev TEACHER_ID —
 * ClassContext and the ChromeGate both consume this.
 *
 * Shape:
 *   teacher  — { teacher_id, email, name, tier, state_code, onboarding_complete } | null
 *   loading  — true until the first /me resolves (or we know there's no token)
 *   authed   — boolean (teacher != null)
 *   refresh  — re-run /me (call after login/onboarding changes)
 *   logout   — clear token + teacher
 */
const AuthContext = createContext(null);

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}

export function AuthProvider({ children }) {
  const [teacher, setTeacher] = useState(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    const token = getAuthToken();
    if (!token) {
      setTeacher(null);
      setLoading(false);
      return null;
    }
    try {
      const me = await apiFetch('/api/v1/auth/me');
      setTeacher(me);
      return me;
    } catch (e) {
      // Bad/expired token — apiFetch already cleared it on 401.
      setTeacher(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  const logout = useCallback(() => {
    clearAuthToken();
    setTeacher(null);
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  return (
    <AuthContext.Provider value={{
      teacher,
      loading,
      authed: !!teacher,
      refresh,
      logout,
    }}>
      {children}
    </AuthContext.Provider>
  );
}
