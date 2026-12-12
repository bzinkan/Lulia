'use client';
import { useState, useRef, useEffect } from 'react';
import { Plus, ChevronDown, CalendarDays } from 'lucide-react';
import { useClassContext } from './ClassContext';
import { useLulia } from './lulia/LuliaContext';
import { SubjectIcon } from '@/lib/subjectIcons';

/** Something is waiting in a class that is not open: a dot on its tab, never its words on this class's pages. */
function WaitingDot({ count }) {
  if (!count) return null;
  const said = `${count} ${count === 1 ? 'thing is' : 'things are'} waiting`;
  return (
    <span title={said} style={{ width: 7, height: 7, borderRadius: 999, background: 'var(--coral)', flexShrink: 0 }}>
      <span className="sr-only">, {said}</span>
    </span>
  );
}

export default function ClassTabBar({ onCreateClick, onEditClick }) {
  const { classes, activeClassId, enterClass, loading } = useClassContext();
  const lulia = useLulia();
  const waitingIn = (id) => (id === activeClassId ? 0 : lulia?.today?.elsewhere?.find((e) => e.class_id === id)?.count || 0);
  const [contextMenu, setContextMenu] = useState(null); // { classId, x, y }
  const [mobileOpen, setMobileOpen] = useState(false);
  const scrollRef = useRef(null);
  const menuRef = useRef(null);

  // Close context menu on outside click
  useEffect(() => {
    function handleClick(e) {
      if (menuRef.current && !menuRef.current.contains(e.target)) setContextMenu(null);
    }
    if (contextMenu) document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, [contextMenu]);

  if (loading || classes.length === 0) return null;

  function handleContextMenu(e, classId) {
    e.preventDefault();
    setContextMenu({ classId, x: e.clientX, y: e.clientY });
  }

  // ── Mobile dropdown ──────────────────────────────────────
  const date = lulia?.today?.today;
  const activeClass = classes.find(c => c.class_id === activeClassId);

  return (
    <>
      {/* Desktop tab bar */}
      <div className="cabinet-classbar hidden sm:block">
        <div className="classbar-inner">
          <div ref={scrollRef} className="hide-scrollbar flex items-center gap-1 overflow-x-auto snap-x">
            {classes.map(cls => {
              const isActive = cls.class_id === activeClassId;
              return (
                <button
                  key={cls.class_id}
                  role="tab"
                  aria-selected={isActive}
                  onClick={() => enterClass(cls.class_id)}
                  onContextMenu={e => handleContextMenu(e, cls.class_id)}
                >
                  <SubjectIcon subject={cls.subject} style={{ width: 19, height: 19, flexShrink: 0 }} />
                  <span>{cls.name}</span>
                  <span style={{
                    fontSize: 9, fontWeight: 600, padding: '1px 5px', borderRadius: 4,
                    background: isActive ? 'var(--cream)' : 'var(--border)',
                    color: isActive ? 'var(--coral)' : 'var(--text-light)',
                  }}>{cls.grade_level}</span>
                  <WaitingDot count={waitingIn(cls.class_id)} />
                </button>
              );
            })}
            <button type="button" onClick={onCreateClick} title="Add a class" aria-label="Add a class"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full hover:bg-warm-card">
              <Plus size={17} />
            </button>
          </div>
          {date && (
            <time className="class-date" dateTime={date}>
              <CalendarDays size={16} aria-hidden />
              {new Date(date + 'T12:00:00').toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })}
            </time>
          )}
        </div>
      </div>

      {/* Mobile dropdown */}
      <div className="mobile-classbar sm:hidden" style={{
        background: 'var(--warm-card)', borderBottom: '1px solid var(--border)',
        position: 'sticky', zIndex: 20,
        padding: '6px 12px',
      }}>
        <button onClick={() => setMobileOpen(!mobileOpen)} style={{
          width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          padding: '8px 12px', borderRadius: 10, border: '1px solid var(--border)',
          background: 'var(--warm-card)', cursor: 'pointer', fontFamily: 'inherit',
        }}>
          <span style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, color: 'var(--text-dark)', fontWeight: 600 }}>
            <SubjectIcon subject={activeClass?.subject} style={{ width: 16, height: 16 }} />
            {activeClass?.name || 'Select a class'}
            <span style={{ fontSize: 9, padding: '1px 5px', borderRadius: 4, background: 'var(--cream)', color: 'var(--coral)', fontWeight: 600 }}>
              {activeClass?.grade_level}
            </span>
          </span>
          <ChevronDown style={{ width: 16, height: 16, color: 'var(--text-light)', transform: mobileOpen ? 'rotate(180deg)' : 'none', transition: 'transform 0.2s' }} />
        </button>

        {mobileOpen && (
          <div style={{
            position: 'absolute', left: 12, right: 12, top: '100%',
            background: 'var(--warm-card)', borderRadius: 12, border: '1px solid var(--border)',
            boxShadow: '0 4px 16px rgba(0,0,0,0.1)', zIndex: 30,
            overflowY: 'auto', maxHeight: 'calc(100dvh - 124px)', marginTop: 4,
          }}>
            {classes.map(cls => {
              const isActive = cls.class_id === activeClassId;
              return (
                <button key={cls.class_id} onClick={() => { setMobileOpen(false); enterClass(cls.class_id); }}
                  style={{
                    width: '100%', display: 'flex', alignItems: 'center', gap: 8,
                    padding: '10px 14px', border: 'none', borderBottom: '1px solid var(--border)',
                    background: isActive ? 'var(--selection-bg)' : 'var(--warm-card)', cursor: 'pointer',
                    fontFamily: 'inherit', fontSize: 13,
                    color: 'var(--text-dark)',
                  }}>
                  <SubjectIcon subject={cls.subject} style={{ width: 15, height: 15, flexShrink: 0 }} />
                  {cls.name}
                  <WaitingDot count={waitingIn(cls.class_id)} />
                  <span style={{ fontSize: 9, padding: '1px 5px', borderRadius: 4, background: isActive ? 'var(--action-terracotta)' : 'var(--border)', color: isActive ? 'white' : 'var(--text-light)', fontWeight: 600, marginLeft: 'auto' }}>
                    {cls.grade_level}
                  </span>
                </button>
              );
            })}
            <button onClick={() => { onCreateClick?.(); setMobileOpen(false); }}
              style={{
                width: '100%', display: 'flex', alignItems: 'center', gap: 8, justifyContent: 'center',
                padding: '10px 14px', border: 'none', background: 'var(--cream)',
                cursor: 'pointer', fontFamily: 'inherit', fontSize: 12,
                color: 'var(--action-terracotta)', fontWeight: 600,
              }}>
              <Plus style={{ width: 14, height: 14 }} /> New Class
            </button>
          </div>
        )}
      </div>

      {/* Context menu (desktop right-click) */}
      {contextMenu && (
        <div ref={menuRef} style={{
          position: 'fixed', left: contextMenu.x, top: contextMenu.y,
          background: 'var(--warm-card)', borderRadius: 10, border: '1px solid var(--border)',
          boxShadow: '0 4px 16px rgba(0,0,0,0.12)', zIndex: 50,
          overflow: 'hidden', minWidth: 140,
        }}>
          {[
            { label: 'Edit details', action: () => { onEditClick?.(contextMenu.classId); setContextMenu(null); } },
            { label: 'Archive', action: () => { /* handled by parent */ onEditClick?.(contextMenu.classId, 'archive'); setContextMenu(null); } },
          ].map(item => (
            <button key={item.label} onClick={item.action}
              style={{
                width: '100%', padding: '8px 14px', border: 'none', background: 'var(--warm-card)',
                cursor: 'pointer', textAlign: 'left', fontSize: 12,
                fontFamily: 'inherit', color: item.label === 'Archive' ? '#EF4444' : 'var(--text-dark)',
              }}
              onMouseEnter={e => e.currentTarget.style.background = 'var(--cream)'}
              onMouseLeave={e => e.currentTarget.style.background = 'white'}>
              {item.label}
            </button>
          ))}
        </div>
      )}

      {/* Hide scrollbar CSS */}
      <style jsx global>{`
        .hide-scrollbar::-webkit-scrollbar { display: none; }
        .hide-scrollbar { scrollbar-width: none; }
      `}</style>
    </>
  );
}
