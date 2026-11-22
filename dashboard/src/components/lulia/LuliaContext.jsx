'use client';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { usePathname } from 'next/navigation';
import { apiFetch } from '@/lib/api';

const LuliaCtx = createContext(null);

export const useLulia = () => useContext(LuliaCtx);

/** What is said on an API failure, in the words the API gave. */
export function problemText(err) {
  const text = String(err?.message || err || '');
  const match = text.match(/\{.*\}$/s);
  if (match) {
    try {
      const body = JSON.parse(match[0]);
      return body.detail || body.error || text;
    } catch { /* fall through */ }
  }
  return text || 'That did not work.';
}

/**
 * The morning note and the list, shared by the Dashboard and the Lulia panel so they
 * can never disagree. Read again on every page change, every few seconds while a
 * sheet is being made, and once more shortly after a shared mistake first appears
 * (its one-line explanation is written after the page has answered).
 */
export function LuliaProvider({ enabled = true, children }) {
  const pathname = usePathname() || '';
  const [today, setToday] = useState(null);
  const [failed, setFailed] = useState(false);
  const labelled = useRef(new Set());

  const refresh = useCallback(async () => {
    if (!enabled) return null;
    try {
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
      const data = await apiFetch(`/api/v1/lulia/today?tz=${encodeURIComponent(tz)}`);
      setToday(data);
      setFailed(false);
      return data;
    } catch {
      setFailed(true);
      return null;
    }
  }, [enabled]);

  useEffect(() => { refresh(); }, [refresh, pathname]);

  const making = !!today?.items?.some((i) => i.draft?.status === 'generating');
  useEffect(() => {
    if (!making) return undefined;
    const timer = setInterval(refresh, 4000);
    return () => clearInterval(timer);
  }, [making, refresh]);

  useEffect(() => {
    const fresh = (today?.items || []).filter((i) => i.kind === 'mistake' && !labelled.current.has(i.item_id));
    if (!fresh.length) return undefined;
    fresh.forEach((i) => labelled.current.add(i.item_id));
    const timer = setTimeout(refresh, 6000);
    return () => clearTimeout(timer);
  }, [today, refresh]);

  const post = useCallback(async (path, options) => {
    const out = await apiFetch(`/api/v1/lulia${path}`, { method: 'POST', ...options });
    await refresh();
    return out;
  }, [refresh]);

  const value = useMemo(() => ({
    today,
    failed,
    refresh,
    run: (id) => post(`/items/${id}/do`),
    later: (id) => post(`/items/${id}/later`),
    back: (id) => post(`/items/${id}/back`),
    dismiss: (id) => post(`/items/${id}/dismiss`),
    done: (id) => post(`/items/${id}/done`),
    discard: (id) => post(`/items/${id}/discard`),
    keep: (assignmentId) => post(`/drafts/${assignmentId}/keep`),
    saveSettings: async (settings) => {
      await apiFetch('/api/v1/lulia/settings', { method: 'PUT', body: JSON.stringify(settings) });
      await refresh();
    },
  }), [today, failed, refresh, post]);

  return <LuliaCtx.Provider value={value}>{children}</LuliaCtx.Provider>;
}
