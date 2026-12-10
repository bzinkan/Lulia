'use client';
import { createContext, useContext, useState, useEffect, useCallback, useRef, useMemo } from 'react';
import { useRouter } from 'next/navigation';
import { apiFetch } from '@/lib/api';
import { workspaceClasses } from '@/lib/studio.mjs';
import { classAddress, keepsItsPlace } from '@/lib/classRoutes.mjs';
import { isClassOptionalRoute, isClassScopedRoute } from '@/lib/routeModes';
import { useAuth } from './AuthContext';

const STORAGE_KEY = 'lulia_active_class_id';

const ClassContext = createContext(null);

export function useClassContext() {
  const ctx = useContext(ClassContext);
  if (!ctx) throw new Error('useClassContext must be used within ClassProvider');
  return ctx;
}

/**
 * A page about one thing of a class (a sheet, a paper) opens in that class: the tab bar, the menu and Lulia's list are
 * that class's. It moves once, when the page learns whose it is; after that the teacher's click decides.
 */
export function useItemClass(classId) {
  const { classes, loading, activeClassId, setActiveClassId } = useClassContext();
  const followed = useRef(null);
  useEffect(() => {
    if (loading || !classId || followed.current === classId) return;
    followed.current = classId;
    if (classId !== activeClassId && classes.some((c) => c.class_id === classId)) setActiveClassId(classId);
  }, [loading, classId, classes, activeClassId, setActiveClassId]);
}

/** Work a click on another class would lose: `ask` runs first and returns whether to go. */
export function useLeaveGuard(active, ask) {
  const { guardLeaving } = useClassContext();
  const latest = useRef(ask);
  latest.current = ask;
  useEffect(() => (active ? guardLeaving(() => latest.current()) : undefined), [active, guardLeaving]);
}

export function ClassProvider({ children }) {
  const router = useRouter();
  // Real teacher identity from /me (replaces the old hardcoded dev TEACHER_ID).
  const { teacher } = useAuth();
  const teacherId = teacher?.teacher_id || null;
  const stateCode = teacher?.state_code || null;

  const environment = teacher?.workspace_environment;
  const [availableClasses, setClasses] = useState([]);
  const classes = useMemo(() => workspaceClasses(availableClasses, environment), [availableClasses, environment]);
  const [activeClassId, setActiveClassIdState] = useState(null);
  const [loading, setLoading] = useState(true);
  // The list could not be read. That is not the same as having no classes, and no page may treat it as that (Phase 141):
  // the chrome says so and offers to try again instead of welcoming a new teacher.
  const [loadFailed, setLoadFailed] = useState(false);

  // The classes as the server has them, or null when they could not be read; the list on screen stays as it was.
  const refreshClasses = useCallback(async () => {
    if (!teacherId) return [];
    try {
      const res = await apiFetch(`/api/v1/classes/?teacher_id=${teacherId}`);
      const active = (res.classes || []).filter(c => !c.archived_at);
      setClasses(active);
      setLoadFailed(false);
      return workspaceClasses(active, environment);
    } catch (e) {
      console.error('Failed to load classes:', e);
      setLoadFailed(true);
      return null;
    }
  }, [teacherId, environment]);

  // Set active class and persist to localStorage. This moves the class and leaves the page where it is: it is for a page
  // that belongs to a class and says so. The teacher's own click on a class is enterClass.
  const activeId = useRef(null);
  activeId.current = activeClassId;
  const setActiveClassId = useCallback((id) => {
    activeId.current = id;
    setActiveClassIdState(id);
    if (typeof window !== 'undefined') {
      if (id) localStorage.setItem(STORAGE_KEY, id);
      else localStorage.removeItem(STORAGE_KEY);
    }
  }, []);

  // Entering a class (Phase 129): the class, its page and everything on it change together. `entering` is the address
  // being opened; until it is there nothing of the class before is drawn. `visit` is a new number for every class entered,
  // so a page that stays at the same address starts again instead of carrying the class before in its state.
  const [entering, setEntering] = useState(null);
  const [visit, setVisit] = useState(0);
  const guards = useRef(new Set());

  const guardLeaving = useCallback((ask) => {
    guards.current.add(ask);
    return () => { guards.current.delete(ask); };
  }, []);

  const arrived = useCallback(() => setEntering(null), []);

  const enterClass = useCallback((id, { ask: asks = true } = {}) => {
    if (!id) return false;
    const { pathname, search } = window.location;
    const here = pathname + search;
    const inClasses = isClassScopedRoute(pathname) || isClassOptionalRoute(pathname);
    const to = inClasses ? classAddress(pathname, search, id) : here;
    const same = id === activeId.current;
    if (same && to === here) return true;
    if (asks) for (const ask of guards.current) if (!ask()) return false;
    setActiveClassId(id);
    if (to === here) {
      if (inClasses && !keepsItsPlace(pathname)) setVisit((n) => n + 1);
      return true;
    }
    setVisit((n) => n + 1);
    setEntering(to);
    if (to.split('?')[0] === pathname) router.replace(to);
    else router.push(to);
    return true;
  }, [router, setActiveClassId]);

  // Load classes once the teacher identity is known; restore active from localStorage. A list that could not be read
  // leaves the stored class alone, so trying again opens the class the teacher was in.
  const loadClasses = useCallback(async () => {
    if (!teacherId) return;
    setLoading(true);
    const active = await refreshClasses();
    if (active) {
      const stored = typeof window !== 'undefined' ? localStorage.getItem(STORAGE_KEY) : null;
      if (stored && active.some(c => c.class_id === stored)) {
        setActiveClassIdState(stored);
      } else if (active.length > 0) {
        setActiveClassId(active[0].class_id);
      } else {
        setActiveClassId(null);
      }
    }
    setLoading(false);
  }, [teacherId, refreshClasses, setActiveClassId]);

  useEffect(() => { loadClasses(); }, [loadClasses]);

  const activeClass = classes.find(c => c.class_id === activeClassId) || null;

  // CRUD operations
  const createClass = useCallback(async (payload) => {
    const res = await apiFetch('/api/v1/classes/', {
      method: 'POST',
      body: JSON.stringify({ ...payload, teacher_id: teacherId }),
    });
    await refreshClasses();
    if (res.class_id) enterClass(res.class_id);
    return res;
  }, [teacherId, refreshClasses, enterClass]);

  const updateClass = useCallback(async (classId, payload) => {
    const res = await apiFetch(`/api/v1/classes/${classId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    await refreshClasses();
    return res;
  }, [refreshClasses]);

  const archiveClass = useCallback(async (classId) => {
    await apiFetch(`/api/v1/classes/${classId}/archive`, { method: 'POST' });
    const updated = await refreshClasses();
    if (!updated) return;      // archived, but the list could not be read again: leave the open class as it is
    // If we archived the active class, open the first that is left
    if (classId === activeClassId && updated.length > 0) {
      enterClass(updated[0].class_id, { ask: false });
    } else if (updated.length === 0) {
      setActiveClassId(null);
    }
  }, [activeClassId, refreshClasses, setActiveClassId, enterClass]);

  const unarchiveClass = useCallback(async (classId) => {
    await apiFetch(`/api/v1/classes/${classId}/unarchive`, { method: 'POST' });
    await refreshClasses();
  }, [refreshClasses]);

  return (
    <ClassContext.Provider value={{
      classes,
      availableClasses,
      environment,
      activeClassId,
      activeClass,
      setActiveClassId,
      enterClass,
      entering,
      arrived,
      visit,
      guardLeaving,
      refreshClasses,
      // No class is on screen because the list could not be read; `loadClasses` tries again.
      classesFailed: loadFailed && classes.length === 0,
      loadClasses,
      createClass,
      updateClass,
      archiveClass,
      unarchiveClass,
      loading,
      teacherId,
      stateCode,
    }}>
      {children}
    </ClassContext.Provider>
  );
}
