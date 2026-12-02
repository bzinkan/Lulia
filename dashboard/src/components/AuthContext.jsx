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
 *   unreachable — the account could not be read and nobody is known to be signed in: Lulia did not answer.
 *                 That is not "signed out", so the gate shows a message, never the sign-in page (Phase 141)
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
  const [noAnswer, setNoAnswer] = useState(false);

  const refresh = useCallback(async () => {
    const token = getAuthToken();
    if (!token) {
      setTeacher(null);
      setNoAnswer(false);
      setLoading(false);
      return null;
    }
    try {
      const me = await apiFetch('/api/v1/auth/me');
      setTeacher(me);
      setNoAnswer(false);
      return me;
    } catch (e) {
      // A bad or expired token, a suspended or deleted account: signed out. Anything else (no connection, a server
      // fault) is a request that did not get through, and whoever was signed in still is.
      if ([401, 403, 404].includes(e?.status) || !getAuthToken()) {
        setTeacher(null);
        setNoAnswer(false);
      } else {
        setNoAnswer(true);
      }
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  const logout = useCallback(() => {
    clearAuthToken();
    setTeacher(null);
    setNoAnswer(false);
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  return (
    <AuthContext.Provider value={{
      teacher,
      loading,
      authed: !!teacher,
      unreachable: noAnswer && !teacher,
      refresh,
      logout,
    }}>
      {children}
    </AuthContext.Provider>
  );
}
