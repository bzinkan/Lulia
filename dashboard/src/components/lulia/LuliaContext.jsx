'use client';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { usePathname } from 'next/navigation';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { useClassContext } from '@/components/ClassContext';
import { connectAndReturn, copyClassLists, takeResume } from '@/lib/googleIntegrations';
import { integrationError } from '@/lib/integrationHandoff.mjs';

const COPY_RESUME = 'lulia-copy-class-list';

const LuliaCtx = createContext(null);

export const useLulia = () => useContext(LuliaCtx);

/** What is said on an API failure, in the words the API gave. */
export function problemText(err) {
  return plainError(err, 'That did not work. Try again in a moment.');
}

/**
 * The morning note and the list, shared by the Dashboard and the Lulia panel so they
 * can never disagree. They are the open class's; what waits in the teacher's other
 * classes is a count on their tabs (`elsewhere`). Read again on every page change, every
 * few seconds while a sheet is being made, and once more shortly after a shared mistake
 * first appears (its one-line explanation is written after the page has answered).
 */
export function LuliaProvider({ enabled = true, children }) {
  const pathname = usePathname() || '';
  const { activeClassId } = useClassContext();
  // An answer is kept with the class it is for: another class's list is never shown, not even for a moment.
  const [kept, setKept] = useState({ classId: null, today: null, failed: false });
  const openClass = useRef(activeClassId);
  openClass.current = activeClassId;
  const lastRead = useRef(0);
  const mine = kept.classId === (activeClassId || null);
  const today = mine ? kept.today : null;
  const failed = mine && kept.failed;
  const labelled = useRef(new Set());

  const refresh = useCallback(async () => {
    if (!enabled || activeClassId !== openClass.current) return null;
    const classId = activeClassId || null;
    // An older refresh must never restore an alert the teacher just cleared.
    const read = ++lastRead.current;
    const still = () => read === lastRead.current && classId === (openClass.current || null);
    try {
      const params = new URLSearchParams({ tz: Intl.DateTimeFormat().resolvedOptions().timeZone || '' });
      if (classId) params.set('class_id', classId);
      const data = await apiFetch(`/api/v1/lulia/today?${params}`);
      if (still()) setKept({ classId, today: data, failed: false });
      return data;
    } catch {
      if (still()) setKept((now) => ({ classId, today: now.classId === classId ? now.today : null, failed: true }));
      return null;
    }
  }, [enabled, activeClassId]);

  useEffect(() => { refresh(); }, [refresh, pathname]);

  // The server checks Classroom hourly. Refresh the in-app counts while the
  // tab stays open and when the teacher returns, without contacting Google.
  const watching = !!today?.classroom_watching;
  useEffect(() => {
    if (!enabled || !watching) return undefined;
    const update = () => { if (!document.hidden) refresh(); };
    document.addEventListener('visibilitychange', update);
    const timer = setInterval(update, 5 * 60 * 1000);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', update);
    };
  }, [enabled, watching, refresh]);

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

  // "Copy from Classroom" on a class with no list (Phase 78). The first time, Google
  // asks to share class lists and comes back here, where the copy finishes.
  const copyClassList = useCallback(async (classId) => {
    try {
      await copyClassLists(classId);
    } catch (err) {
      if (integrationError(err).code !== 'classroom_roster_required') throw new Error(integrationError(err).message);
      await connectAndReturn('classroom', { roster: true, resume: { action: COPY_RESUME, classId } });
      return;
    }
    await refresh();
  }, [refresh]);

  useEffect(() => {
    if (!enabled) return;
    const resume = takeResume((r) => r.action === COPY_RESUME);
    if (resume?.classId) copyClassList(resume.classId).catch(() => refresh());
  }, [enabled]); // eslint-disable-line react-hooks/exhaustive-deps

  const value = useMemo(() => ({
    today,
    failed,
    refresh,
    copyClassList,
    run: (id) => post(`/items/${id}/do`),
    later: (id) => post(`/items/${id}/later`),
    back: (id) => post(`/items/${id}/back`),
    dismiss: (id) => post(`/items/${id}/dismiss`),
    done: (id) => post(`/items/${id}/done`),
    discard: (id) => post(`/items/${id}/discard`),
    keep: (assignmentId) => post(`/drafts/${assignmentId}/keep`),
  }), [today, failed, refresh, post, copyClassList]);

  return <LuliaCtx.Provider value={value}>{children}</LuliaCtx.Provider>;
}
