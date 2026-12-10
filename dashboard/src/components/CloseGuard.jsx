'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { AlertTriangle } from 'lucide-react';
import { closeWords, stableKey } from '@/lib/closeGuard.mjs';

/**
 * A window with a Save asks before it closes while it holds something not saved (Brian, 2026-12-09: a click outside Add
 * a unit closed it and he had to start over). Route every way the window closes (the backdrop, Escape, X, Cancel)
 * through `requestClose`, and render `guard` anywhere inside the window. Saving closes the window through its own
 * callback, which never asks. While the work is not saved, reloading or closing the browser tab asks too.
 *
 * `unsaved`: whether closing now would lose what the teacher entered. `close`: what closing does. `inline`: draw the
 * question inside the window instead of over the page, for a browser <dialog> opened with showModal, which sits above
 * anything else on the page.
 */
export function useCloseGuard(unsaved, close, { what = '', inline = false } = {}) {
  const [asking, setAsking] = useState(false);
  const latest = useRef({ unsaved, close });
  latest.current = { unsaved, close };

  const requestClose = useCallback(() => {
    if (latest.current.unsaved) setAsking(true);
    else latest.current.close?.();
  }, []);

  useEffect(() => {
    if (!unsaved) return undefined;
    const onLeave = (event) => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', onLeave);
    return () => window.removeEventListener('beforeunload', onLeave);
  }, [unsaved]);

  const keep = useCallback(() => setAsking(false), []);
  const leave = useCallback(() => { setAsking(false); latest.current.close?.(); }, []);
  const guard = asking ? <ClosePrompt what={what} inline={inline} onKeep={keep} onLeave={leave} /> : null;
  return { requestClose, guard, asking };
}

/**
 * Whether `value` differs from what it was when `ready` first came true: for a window that edits something it loaded.
 * Leave `ready` true for a window whose starting values are there when it opens.
 */
export function useChangedSince(value, ready = true) {
  const now = stableKey(value);
  const start = useRef(null);
  if (ready && start.current === null) start.current = now;
  return start.current !== null && start.current !== now;
}

/** The question itself, over every window. Keep editing is the answer when the teacher looks away: the backdrop and Escape. */
function ClosePrompt({ what, inline, onKeep, onLeave }) {
  const words = closeWords(what);
  const keepButton = useRef(null);
  const leaveButton = useRef(null);

  useEffect(() => {
    const before = document.activeElement;
    keepButton.current?.focus();
    // Escape answers this question only; the window underneath must not hear it and ask again.
    const onKey = (event) => {
      if (event.key !== 'Escape') return;
      event.preventDefault();
      event.stopImmediatePropagation();
      onKeep();
    };
    window.addEventListener('keydown', onKey, true);
    return () => {
      window.removeEventListener('keydown', onKey, true);
      if (before && document.contains(before)) before.focus?.();
    };
  }, [onKeep]);

  if (typeof document === 'undefined') return null;
  const prompt = (
    <div className="fixed inset-0 z-[200] flex items-center justify-center p-4" style={{ background: 'rgba(43,27,23,0.35)' }}
      onClick={(event) => { event.stopPropagation(); onKeep(); }}>
      <div role="alertdialog" aria-modal="true" aria-labelledby="close-guard-title" aria-describedby="close-guard-body"
        className="w-full max-w-[420px] rounded-2xl p-5" onClick={(event) => event.stopPropagation()}
        // A portal's events still reach the window's own handlers through React: Tab must stay in this question.
        onKeyDown={(event) => {
          event.stopPropagation();
          if (event.key !== 'Tab') return;
          event.preventDefault();
          (document.activeElement === keepButton.current ? leaveButton : keepButton).current?.focus();
        }}
        style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', boxShadow: '0 12px 36px rgba(60,40,20,0.28)' }}>
        <div className="flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 mt-0.5 flex-shrink-0" style={{ color: 'var(--amber)' }} aria-hidden="true" />
          <div>
            <p id="close-guard-title" className="font-serif text-[19px] leading-snug" style={{ color: 'var(--text-dark)' }}>{words.title}</p>
            <p id="close-guard-body" className="mt-1 text-[13.5px]" style={{ color: 'var(--text-mid)' }}>{words.body}</p>
          </div>
        </div>
        <div className="mt-5 flex flex-wrap justify-end gap-2">
          <button type="button" ref={leaveButton} onClick={onLeave} className="action-secondary rounded-xl px-4 py-2.5 text-sm font-bold">{words.leave}</button>
          <button type="button" ref={keepButton} onClick={onKeep} className="action-primary rounded-xl px-4 py-2.5 text-sm font-bold">{words.keep}</button>
        </div>
      </div>
    </div>
  );
  return inline ? prompt : createPortal(prompt, document.body);
}
