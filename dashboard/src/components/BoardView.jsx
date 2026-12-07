'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { ChevronLeft, ChevronRight, Loader2, Maximize2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { fitted, turnFor, turned } from '@/lib/boardPictures.mjs';
import { dayStory, storyHeading } from '@/lib/weekStory.mjs';

/**
 * A day's learning objectives and agenda, large enough to project for the class
 * and for a visitor from the office (Phase 84). No model call: it shows the plan.
 * With the day's teacher guide (`guideId`, Phase 119) its board pictures come after,
 * one at a time: the arrow keys or a clicker turn them.
 *
 * day: { title, date (YYYY-MM-DD) | null, learning_objectives: [], procedures: [{ phase, duration_minutes }] }
 */
export default function BoardView({ day = null, className, guideId = null, onClose }) {
  const panel = useRef(null);
  const [mounted, setMounted] = useState(false);
  const [pictures, setPictures] = useState(null);      // { html, count, width, height } | { failed }
  const [at, setAt] = useState(0);
  useEffect(() => setMounted(true), []);

  useEffect(() => {
    if (!guideId) return undefined;
    let live = true;
    apiFetch(`/api/v1/assignments/${guideId}/board`)
      .then(r => { if (live) setPictures(r); })
      .catch(() => { if (live) setPictures({ failed: true }); });
    return () => { live = false; };
  }, [guideId]);

  const first = day ? 1 : 0;                            // the objectives are the first page
  const count = first + (pictures?.count || 0);
  const turn = useCallback(by => setAt(now => turned(now, by, count)), [count]);

  useEffect(() => {
    const onKey = event => {
      if (event.key === 'Escape') { onClose(); return; }
      // A button the teacher is on keeps its own Space and Enter.
      if (event.target?.closest?.('button') && ['Enter', ' '].includes(event.key)) return;
      const by = guideId ? turnFor(event.key) : 0;
      if (by) { event.preventDefault(); turn(by); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose, turn, guideId]);

  if (!mounted) return null;
  const button = { border: '1px solid #E7E5E4', background: 'white' };
  const showing = at - first;                           // the picture on show, or -1 on the objectives
  // Drawn on the page's body so the app's sidebar and buttons never sit on top of it.
  return createPortal(
    <div ref={panel} role="dialog" aria-modal="true" aria-label={showing >= 0 ? 'Board pictures' : 'Learning objectives for the board'}
      className="fixed inset-0 flex flex-col" style={{ background: 'white', color: '#1C1917', zIndex: 2147483000 }}>
      <div className="absolute right-4 top-4 z-10 flex gap-2 print:hidden">
        <button type="button" aria-label="Full screen" onClick={() => panel.current?.requestFullscreen?.()} className="p-2 rounded-xl" style={button}>
          <Maximize2 className="w-6 h-6" />
        </button>
        <button type="button" aria-label="Close" onClick={onClose} className="p-2 rounded-xl" style={button}>
          <X className="w-6 h-6" />
        </button>
      </div>

      <div className="flex-1 min-h-0">
        {showing < 0 ? <Objectives day={day} className={className} />
          : pictures?.html ? <Picture pictures={pictures} index={showing} />
            : (
              <div className="h-full flex items-center justify-center text-[24px]" role="status" style={{ color: '#78716C' }}>
                {pictures?.failed ? 'The pictures could not be opened. Close this and try again.'
                  : <span className="inline-flex items-center gap-3"><Loader2 className="w-6 h-6 animate-spin" /> Opening the pictures…</span>}
              </div>
            )}
      </div>

      {guideId && (
        <div className="flex items-center justify-center gap-4 py-2 print:hidden" style={{ borderTop: '1px solid #F5F5F4' }}>
          <button type="button" aria-label="Previous" disabled={at === 0} onClick={() => turn(-1)} className="p-2 rounded-xl disabled:opacity-30" style={button}>
            <ChevronLeft className="w-6 h-6" />
          </button>
          <span className="text-[16px] font-bold min-w-[190px] text-center" aria-live="polite" style={{ color: '#57534E' }}>
            {pictures?.failed ? 'The pictures could not be opened' : !pictures ? 'Opening the pictures…'
              : showing < 0 ? `Objectives, then ${pictures.count} picture${pictures.count === 1 ? '' : 's'}`
                : `Picture ${showing + 1} of ${pictures.count}`}
          </span>
          <button type="button" aria-label="Next" disabled={!pictures?.count || at >= count - 1} onClick={() => turn(1)} className="p-2 rounded-xl disabled:opacity-30" style={button}>
            <ChevronRight className="w-6 h-6" />
          </button>
        </div>
      )}
    </div>,
    document.body,
  );
}

/** One picture of the page that holds them all, as large as the space allows. The page runs no script. */
function Picture({ pictures, index }) {
  const box = useRef(null);
  const [scale, setScale] = useState(0);
  const { width, height, count } = pictures;
  useEffect(() => {
    const el = box.current;
    if (!el) return undefined;
    const measure = () => setScale(fitted(el.clientWidth, el.clientHeight, width, height));
    measure();
    const watcher = new ResizeObserver(measure);
    watcher.observe(el);
    return () => watcher.disconnect();
  }, [width, height]);
  return (
    <div ref={box} className="h-full w-full flex items-center justify-center overflow-hidden">
      <div style={{ width: width * scale, height: height * scale, overflow: 'hidden', flex: 'none' }}>
        <iframe title={`Board picture ${index + 1}`} sandbox="" srcDoc={pictures.html} tabIndex={-1} scrolling="no"
          style={{ width, height: height * count, maxWidth: 'none', border: 0, pointerEvents: 'none', transformOrigin: '0 0',
            transform: `scale(${scale || 0.001}) translateY(${-index * height}px)` }} />
      </div>
    </div>
  );
}

function Objectives({ day, className }) {
  const when = day.date
    ? new Date(`${day.date}T12:00:00`).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })
    : '';
  const objectives = day.learning_objectives || [];
  const agenda = (day.procedures || []).filter(step => step.phase);
  const story = dayStory(day);
  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-5xl mx-auto px-10 py-8">
        <div className="pr-28">
          <p className="text-[20px] font-bold" style={{ color: '#78716C' }}>{[className, when].filter(Boolean).join(' · ')}</p>
          <h1 className="font-serif text-[44px] leading-tight mt-1">{day.title || 'Today'}</h1>
        </div>

        {story && (
          <section className="mt-8">
            <h2 className="text-[22px] font-bold uppercase tracking-wider" style={{ color: '#6BA08A' }}>{storyHeading(story)}</h2>
            <p className="font-serif text-[48px] leading-snug mt-2">{story.question}</p>
          </section>
        )}

        <section className="mt-8">
          <h2 className="text-[22px] font-bold uppercase tracking-wider" style={{ color: '#D86C52' }}>
            Learning {objectives.length === 1 ? 'objective' : 'objectives'}
          </h2>
          {objectives.length ? (
            <ul className="mt-3 space-y-3">
              {objectives.map(text => <li key={text} className="font-serif text-[40px] leading-snug">{text}</li>)}
            </ul>
          ) : (
            <p className="mt-3 text-[24px]" style={{ color: '#78716C' }}>This lesson has no learning objective yet.</p>
          )}
        </section>

        {agenda.length > 0 && (
          <section className="mt-10">
            <h2 className="text-[22px] font-bold uppercase tracking-wider" style={{ color: '#4E8C96' }}>Today</h2>
            <ol className="mt-3 space-y-2">
              {agenda.map((step, index) => (
                <li key={index} className="flex items-baseline justify-between gap-6 text-[28px]"
                  style={{ borderBottom: '1px solid #F5F5F4' }}>
                  <span>{step.phase}</span>
                  {step.duration_minutes ? <span style={{ color: '#78716C' }}>{step.duration_minutes} min</span> : null}
                </li>
              ))}
            </ol>
          </section>
        )}
      </div>
    </div>
  );
}
