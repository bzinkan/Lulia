'use client';

import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { ChevronLeft, ChevronRight, Maximize2, Minimize2, X } from 'lucide-react';
import { turnFor } from '@/lib/boardPictures.mjs';
import styles from './ProjectionRoom.module.css';

const focusable = 'button:not(:disabled), a[href], [tabindex="0"]';

export function NightLabControls({ children, canBack, canAdvance, onTurn, action }) {
  return (
    <nav className={styles.controls} aria-label="Presentation controls">
      <button type="button" aria-label="Previous slide" disabled={!canBack} onClick={() => onTurn(-1)}>
        <ChevronLeft aria-hidden size={18} />
      </button>
      <span role="status" className={styles.position}>{children}</span>
      <button type="button" aria-label="Next slide" disabled={!canAdvance} onClick={() => onTurn(1)}>
        <ChevronRight aria-hidden size={18} />
      </button>
      {action}
    </nav>
  );
}

/** The modal top layer isolates the presentation from the application, including any already open lesson dialog. */
export default function NightLabWindow({ title, children, onClose, onTurn }) {
  const dialog = useRef(null);
  const screen = useRef(null);
  const [canFullscreen, setCanFullscreen] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [fullscreenFailed, setFullscreenFailed] = useState(false);

  useEffect(() => {
    const node = dialog.current;
    const viewport = screen.current;
    if (!node || !viewport) return undefined;
    const opener = document.activeElement;
    const { scrollX, scrollY } = window;
    const root = document.documentElement;
    const previousOverflow = root.style.overflow;
    node.showModal();
    root.style.overflow = 'hidden';
    viewport.focus({ preventScroll: true });
    setCanFullscreen(Boolean(document.fullscreenEnabled && viewport.requestFullscreen));
    const changed = () => setFullscreen(document.fullscreenElement === viewport);
    document.addEventListener('fullscreenchange', changed);
    return () => {
      document.removeEventListener('fullscreenchange', changed);
      if (document.fullscreenElement === viewport) document.exitFullscreen().catch(() => {});
      node.close();
      root.style.overflow = previousOverflow;
      if (opener?.isConnected) opener.focus?.({ preventScroll: true });
      window.scrollTo({ left: scrollX, top: scrollY, behavior: 'instant' });
    };
  }, []);

  async function toggleFullscreen() {
    setFullscreenFailed(false);
    try {
      if (document.fullscreenElement === screen.current) await document.exitFullscreen();
      else await screen.current.requestFullscreen();
    } catch {
      setFullscreenFailed(true);
    }
  }

  function handleKey(event) {
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      onClose();
      return;
    }
    if (event.key === 'Tab') {
      const controls = [...screen.current.querySelectorAll(focusable)].filter(el => el.getClientRects().length);
      const first = controls[0], last = controls[controls.length - 1];
      const active = document.activeElement;
      if (first && ((event.shiftKey && (active === first || active === screen.current)) || (!event.shiftKey && active === last))) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      }
      return;
    }
    if (event.altKey || event.ctrlKey || event.metaKey || !onTurn) return;
    if (event.target.closest?.('button, a') && ['Enter', ' '].includes(event.key)) return;
    const change = turnFor(event.key);
    if (change) {
      event.preventDefault();
      event.stopPropagation();
      onTurn(change);
    }
  }

  if (typeof document === 'undefined') return null;
  return createPortal(
    <dialog ref={dialog} className={styles.window} aria-label={`Night Lab — ${title}`}
      onClick={event => event.stopPropagation()} onKeyDown={handleKey} onCancel={event => { event.preventDefault(); onClose(); }}>
      <section className={styles.screen} ref={screen} tabIndex={-1}>
        <header className={styles.windowBar}>
          <div className={styles.identity}>
            <span className={styles.roomName}>Night Lab</span>
            <span className={styles.lessonTitle}>{title}</span>
          </div>
          <div className={styles.windowButtons}>
            {canFullscreen && (
              <button type="button" onClick={toggleFullscreen} aria-pressed={fullscreen}
                aria-label={fullscreen ? 'Leave browser full screen' : 'Enter browser full screen'}>
                {fullscreen ? <Minimize2 aria-hidden size={17} /> : <Maximize2 aria-hidden size={17} />}
                <span>{fullscreen ? 'Leave full screen' : 'Full screen'}</span>
              </button>
            )}
            <button type="button" className={styles.close} onClick={onClose} aria-label="Exit presentation">
              <X aria-hidden size={18} /><span>Exit</span>
            </button>
          </div>
        </header>
        {fullscreenFailed && <p className={styles.message} role="status">Your browser kept the presentation in this window.</p>}
        {children}
      </section>
    </dialog>, document.body
  );
}
