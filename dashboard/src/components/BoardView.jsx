'use client';

import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Maximize2, X } from 'lucide-react';

/**
 * A day's learning objectives and agenda, large enough to project for the class
 * and for a visitor from the office (Phase 84). No model call: it shows the plan.
 *
 * day: { title, date (YYYY-MM-DD) | null, learning_objectives: [], procedures: [{ phase, duration_minutes }] }
 */
export default function BoardView({ day, className, onClose }) {
  const panel = useRef(null);
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  useEffect(() => {
    const onKey = event => { if (event.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const when = day.date
    ? new Date(`${day.date}T12:00:00`).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })
    : '';
  const objectives = day.learning_objectives || [];
  const agenda = (day.procedures || []).filter(step => step.phase);

  if (!mounted) return null;
  // Drawn on the page's body so the app's sidebar and buttons never sit on top of it.
  return createPortal(
    <div ref={panel} role="dialog" aria-modal="true" aria-label="Learning objectives for the board"
      className="fixed inset-0 overflow-y-auto" style={{ background: 'white', color: '#1C1917', zIndex: 2147483000 }}>
      <div className="max-w-5xl mx-auto px-10 py-8">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-[20px] font-bold" style={{ color: '#78716C' }}>{[className, when].filter(Boolean).join(' · ')}</p>
            <h1 className="font-serif text-[44px] leading-tight mt-1">{day.title || 'Today'}</h1>
          </div>
          <div className="flex gap-2 print:hidden">
            <button type="button" aria-label="Full screen" onClick={() => panel.current?.requestFullscreen?.()}
              className="p-2 rounded-xl" style={{ border: '1px solid #E7E5E4' }}>
              <Maximize2 className="w-6 h-6" />
            </button>
            <button type="button" aria-label="Close" onClick={onClose} className="p-2 rounded-xl" style={{ border: '1px solid #E7E5E4' }}>
              <X className="w-6 h-6" />
            </button>
          </div>
        </div>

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
    </div>,
    document.body,
  );
}
