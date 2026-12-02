'use client';

import { useEffect, useRef, useState } from 'react';
import { Loader2, Send, Undo2 } from 'lucide-react';

/**
 * Tell Lulia what to change: the box under a week's preview and under its built pack (Phase 118).
 * `onSend(message)` answers true when it was taken, else the teacher's words go back in the box.
 */
export default function ChangeBox({ id, title = 'Tell Lulia what to change', chat = [], busy = false, busyText, canUndo = false, onUndo, onSend,
  placeholder, hint, feedback, disabled = false }) {
  const [text, setText] = useState('');
  const [sending, setSending] = useState('');
  const list = useRef(null);
  const shown = sending ? [...chat, { role: 'teacher', text: sending }] : chat;

  useEffect(() => {
    const el = list.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [shown.length, busy]);

  async function send(event) {
    event?.preventDefault?.();
    const message = text.trim();
    if (!message || busy || disabled) return;
    setText(''); setSending(message);
    const taken = await onSend(message);
    setSending('');
    if (!taken) setText(message);
  }

  return (
    <div className="mt-5 pt-4" style={{ borderTop: '1px solid var(--border)' }}>
      <div className="flex flex-wrap items-center gap-3 mb-2">
        <h3 className="font-serif text-[18px]" style={{ color: 'var(--text-dark)' }}>{title}</h3>
        {canUndo && (
          <button type="button" onClick={onUndo} disabled={busy || disabled}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-[12px] font-bold disabled:opacity-50"
            style={{ background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
            <Undo2 className="w-3.5 h-3.5" /> Undo last change
          </button>
        )}
      </div>

      {(shown.length > 0 || busy) && (
        <div ref={list} aria-live="polite" className="space-y-2 max-h-[220px] overflow-y-auto mb-3 pr-1">
          {shown.map((entry, index) => (
            <div key={index} className={`flex ${entry.role === 'teacher' ? 'justify-end' : 'justify-start'}`}>
              <p className="max-w-[80%] rounded-xl px-3 py-2 text-[13px]"
                style={entry.role === 'teacher'
                  ? { background: 'var(--coral)', color: 'white' }
                  : { background: 'var(--cream)', color: 'var(--text-dark)', border: '1px solid var(--border)' }}>
                {entry.text}
              </p>
            </div>
          ))}
          {busy && (
            <div className="flex items-center gap-2 text-[13px]" role="status" style={{ color: 'var(--text-mid)' }}>
              {/* Clipped to its own square: turning, its corners reached 1px past the box's bottom on some
                  frames and the box's scrollbar flicked in and out (Phase 105). */}
              <span className="inline-flex w-4 h-4 shrink-0 overflow-hidden"><Loader2 className="w-4 h-4 animate-spin" /></span>
              {busyText}
            </div>
          )}
        </div>
      )}

      <form onSubmit={send} className="flex gap-2">
        <label htmlFor={id} className="sr-only">{title}</label>
        <input id={id} value={text} maxLength={600} disabled={busy || disabled} onChange={e => setText(e.target.value)} placeholder={placeholder}
          className="flex-1 min-w-0 rounded-xl px-3 py-2.5 text-[13px]"
          style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }} />
        <button type="submit" disabled={busy || disabled || !text.trim()}
          className="action-primary inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl text-sm font-bold">
          <Send className="w-4 h-4" /> Send
        </button>
      </form>
      <div aria-live="polite">{feedback}</div>
      {hint && <p className="text-[12px] mt-2" style={{ color: 'var(--text-light)' }}>{hint}</p>}
    </div>
  );
}
