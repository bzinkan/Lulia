'use client';
import { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { apiFetch, discardSession, hasSession, sessionEpoch, SESSION_SIGNAL, SESSION_TAB } from '@/lib/api';
import { forgetGoogleProviders } from '@/lib/googleIntegrations';
import { forgetPictures } from '@/components/chat/ChatPicture';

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
  const [logoutFailed, setLogoutFailed] = useState(false);
  const request = useRef(0);
  const query = useQueryClient();
  const currentEpoch = useRef(sessionEpoch());

  const clear = useCallback((notify = false) => {
    request.current++;
    discardSession({ notify });
    query.clear();
    forgetGoogleProviders();
    forgetPictures();
    setTeacher(null);
    setNoAnswer(false);
    setLoading(false);
  }, [query]);

  const refresh = useCallback(async ({ passwordChanged = false } = {}) => {
    const serial = ++request.current;
    if (currentEpoch.current !== sessionEpoch()) {
      currentEpoch.current = sessionEpoch();
      query.clear();
      forgetGoogleProviders();
      forgetPictures();
      // Only the authenticated change-password endpoint is guaranteed to
      // rotate the session without changing the actor. Keep its success UI.
      if (!passwordChanged) {
        setTeacher(null);
        setLoading(true);
      }
    }
    try {
      const me = await apiFetch('/api/v1/auth/me');
      if (serial !== request.current) return null;
      setTeacher(me);
      setNoAnswer(false);
      return me;
    } catch (e) {
      if (serial !== request.current || e.name === 'AbortError') return null;
      if ([401, 403, 404].includes(e?.status)) {
        if (hasSession()) clear();
        else setTeacher(null);
      } else {
        // Keep an authenticated tab usable for retries, never guess who a
        // previously unauthenticated browser belongs to.
        setNoAnswer(true);
      }
      return null;
    } finally {
      if (serial === request.current) setLoading(false);
    }
  }, [clear, query]);

  const logout = useCallback(async () => {
    setLoading(true);
    setLogoutFailed(false);
    try {
      await apiFetch('/api/v1/auth/logout', { method: 'POST' });
    } catch (error) {
      if (error.status !== 401) {
        setLogoutFailed(true);
        return;
      }
    }
    clear(true);
    window.location.replace('/login');
  }, [clear]);

  useEffect(() => {
    try {
      window.localStorage.removeItem('lulia.auth.token');
      window.localStorage.removeItem('admin_token');
    } catch {}
    refresh();
    let leaving = false;
    function changed() {
      // Storage and BroadcastChannel can deliver the same event.
      if (leaving) return;
      leaving = true;
      // A hard navigation also drops any mounted page, cached router state,
      // open preview and extension bridge belonging to the previous user.
      document.body.hidden = true;
      clear();
      window.location.replace('/login');
    }
    function storage(e) { if (e.key === SESSION_SIGNAL || e.key === null) changed(); }
    function restore(e) { if (e.persisted) window.location.reload(); }
    function hide(e) { if (e.persisted) document.body.hidden = true; }
    function check() { if (hasSession()) refresh(); }
    const channel = window.BroadcastChannel ? new BroadcastChannel(SESSION_SIGNAL) : null;
    if (channel) channel.onmessage = e => { if (e.data !== SESSION_TAB) changed(); };
    window.addEventListener('storage', storage);
    window.addEventListener('pagehide', hide);
    window.addEventListener('pageshow', restore);
    window.addEventListener('focus', check);
    return () => {
      request.current++;
      channel?.close();
      window.removeEventListener('storage', storage);
      window.removeEventListener('pagehide', hide);
      window.removeEventListener('pageshow', restore);
      window.removeEventListener('focus', check);
    };
  }, [refresh, clear]);

  if (logoutFailed) return <div className="p-8" role="alert">
    <p>Sign-out couldn’t be confirmed. Keep this browser private and try again.</p>
    <button type="button" className="action-primary mt-4" onClick={logout}>Retry sign-out</button>
  </div>;

  return (
    <AuthContext.Provider value={{
      teacher, loading, authed: !!teacher, unreachable: noAnswer && !teacher, refresh, logout,
    }}>
      {children}
    </AuthContext.Provider>
  );
}
