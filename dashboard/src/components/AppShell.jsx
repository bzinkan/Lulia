'use client';
import { createContext, Fragment, Suspense, useEffect, useState } from 'react';
import { usePathname, useSearchParams } from 'next/navigation';
import { useClassContext } from './ClassContext';
import { isStandaloneRoute, isClassOptionalRoute } from '@/lib/routeModes';
import { keepsItsPlace } from '@/lib/classRoutes.mjs';
import StudioSectionBar from './studio/StudioSectionBar';
import ClassTabBar from './ClassTabBar';
import ClassFormModal from './ClassFormModal';
import Image from 'next/image';
import { Loader2, Plus } from 'lucide-react';

export const ClassMenuActions = createContext(null);

const ENTER_AT_MOST = 8000;   // a page that never came is shown rather than waited for

/** The class being entered has its page once the router is at its address. */
function Arrival({ to, onArrive }) {
  const pathname = usePathname() || '';
  const search = useSearchParams().toString();
  const here = search ? `${pathname}?${search}` : pathname;
  useEffect(() => { if (to && to === here) onArrive(); }, [to, here, onArrive]);
  return null;
}

function AppShellInner({ children }) {
  const { environment, classes, activeClass, loading, createClass, updateClass, archiveClass, entering, arrived, visit } = useClassContext();
  const pathname = usePathname() || '';
  const classOptional = isClassOptionalRoute(pathname);
  const [showModal, setShowModal] = useState(false);
  const [editClass, setEditClass] = useState(null);
  const [showArchiveConfirm, setShowArchiveConfirm] = useState(null);

  useEffect(() => {
    if (!entering) return undefined;
    const timer = setTimeout(arrived, ENTER_AT_MOST);
    return () => clearTimeout(timer);
  }, [entering, arrived]);

  function handleEditClick(classId, action) {
    if (action === 'archive') {
      const cls = classes.find(c => c.class_id === classId);
      setShowArchiveConfirm(cls);
    } else {
      const cls = classes.find(c => c.class_id === classId);
      setEditClass(cls);
      setShowModal(true);
    }
  }

  async function handleArchiveConfirm() {
    if (showArchiveConfirm) {
      await archiveClass(showArchiveConfirm.class_id);
      setShowArchiveConfirm(null);
    }
  }

  return (
    <>
      <Suspense fallback={null}><Arrival to={entering} onArrive={arrived} /></Suspense>

      {/* Class Tab Bar */}
      {!loading && classes.length > 0 && pathname !== '/create' && (
        environment === 'high_school' ? <StudioSectionBar /> : <ClassTabBar
          onCreateClick={() => { setEditClass(null); setShowModal(true); }}
          onEditClick={handleEditClick}
        />
      )}

      {/* Empty state when no classes (the Create page handles it in the chat) */}
      {!loading && classes.length === 0 && !classOptional && (
        <div style={{
          background: 'var(--warm-card)', borderBottom: '1px solid var(--border)',
          padding: '24px 16px', textAlign: 'center',
        }}>
          <Image src="/icons/graduation.png" alt="" width={48} height={48} style={{ margin: '0 auto 8px' }} />
          <h2 className="font-serif" style={{ fontSize: 18, color: 'var(--text-dark)', marginBottom: 4 }}>
            Welcome to Lulia Lesson Lab
          </h2>
          <p style={{ fontSize: 13, color: 'var(--text-mid)', maxWidth: 480, margin: '0 auto 16px', lineHeight: 1.5 }}>
            Create your first class to get started. Each class keeps its own standards, curriculum, and materials separate so Lulia&apos;s AI stays focused on the right grade and subject.
          </p>
          <button className="action-primary" onClick={() => { setEditClass(null); setShowModal(true); }}
            style={{
              padding: '10px 24px', borderRadius: 10, border: 'none',
              cursor: 'pointer', fontSize: 14, fontWeight: 600,
              display: 'inline-flex', alignItems: 'center', gap: 8,
            }}>
            <Plus style={{ width: 16, height: 16 }} /> Create your first class
          </button>
        </div>
      )}

      {/* Main content */}
      <ClassMenuActions.Provider value={{
        add: () => { setEditClass(null); setShowModal(true); },
        edit: handleEditClick,
      }}>
        {/* A class clicked open starts its page again (the key), and while its address is still coming the page of the
            class before is already gone, so nothing of it can be read, saved or pressed (Phase 129). */}
        <div className={pathname === '/create' ? 'p-3 sm:p-6' : 'teacher-content'}>
          {entering ? (
            <p role="status" className="py-16 flex items-center justify-center gap-2 text-[14px]" style={{ color: 'var(--text-mid)' }}>
              <Loader2 className="w-5 h-5 animate-spin" aria-hidden /> Opening {activeClass?.name || 'your class'}…
            </p>
          ) : <Fragment key={keepsItsPlace(pathname) ? 'stays' : visit}>{children}</Fragment>}
        </div>
      </ClassMenuActions.Provider>

      {/* Create/Edit modal */}
      {showModal && (
        <ClassFormModal
          existingClass={editClass}
          onSubmit={editClass
            ? (payload) => updateClass(editClass.class_id, payload)
            : (payload) => createClass(payload)
          }
          onClose={() => { setShowModal(false); setEditClass(null); }}
        />
      )}

      {/* Archive confirmation */}
      {showArchiveConfirm && (
        <div style={{
          position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.4)',
          display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 100,
        }} onClick={() => setShowArchiveConfirm(null)}>
          <div style={{
            background: 'var(--warm-card)', borderRadius: 16, width: '100%', maxWidth: 380,
            padding: 24, boxShadow: '0 8px 32px rgba(60,40,20,0.15)', margin: '0 16px',
          }} onClick={e => e.stopPropagation()}>
            <h3 className="font-serif" style={{ fontSize: 18, color: 'var(--text-dark)', marginBottom: 8 }}>
              Archive {showArchiveConfirm.name}?
            </h3>
            <p style={{ fontSize: 13, color: 'var(--text-mid)', lineHeight: 1.5, marginBottom: 20 }}>
              Its materials and lesson plans will be preserved but hidden from your active tabs. You can restore it later from Settings.
            </p>
            <div style={{ display: 'flex', gap: 10 }}>
              <button onClick={() => setShowArchiveConfirm(null)}
                style={{ flex: 1, padding: '10px 0', borderRadius: 10, border: '1px solid var(--border)', background: 'var(--warm-card)', cursor: 'pointer', fontSize: 13, color: 'var(--text-mid)' }}>
                Cancel
              </button>
              <button onClick={handleArchiveConfirm}
                style={{ flex: 1, padding: '10px 0', borderRadius: 10, border: 'none', background: '#EF4444', color: 'white', cursor: 'pointer', fontSize: 13, fontWeight: 600 }}>
                Archive
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

export default function AppShell({ children }) {
  const pathname = usePathname() || '';
  // Student-facing / live-game routes get no dashboard chrome (no ClassTabBar, no wrappers).
  if (isStandaloneRoute(pathname)) {
    return <>{children}</>;
  }
  // ClassProvider is now hoisted above the chrome (ChromeGate), so this just
  // renders the environment-mode inner shell (tab bar + content + modals).
  return <AppShellInner>{children}</AppShellInner>;
}
