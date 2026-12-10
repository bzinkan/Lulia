'use client';

import { useEffect, useRef, useState } from 'react';
import { Loader2, Send, Undo2 } from 'lucide-react';
import useChatPictures from '@/components/chat/useChatPictures';
import { AttachPicture, PictureTray } from '@/components/chat/PictureTray';
import { ChatPictures } from '@/components/chat/ChatPicture';
import { NEEDS_WORDS, canSend } from '@/lib/chatPictures.mjs';

/**
 * Tell Lulia what to change: the box under a week's preview and under its built pack (Phase 118).
 * `onSend(message, pictureIds)` answers true when it was taken, else the teacher's words and pictures go back in the
 * box. It answers 'words' when the words were dealt with and the pictures were not used (a request about dates,
 * which the page settles itself): those stay in the box. A picture pasted, dropped or attached here shows Lulia what
 * the teacher means (Phase 144); it always goes with words, because a week has many things a picture could be for.
 */
export default function ChangeBox({ id, title = 'Tell Lulia what to change', chat = [], busy = false, busyText, canUndo = false, onUndo, onSend,
  placeholder, hint, feedback, disabled = false }) {
  const [text, setText] = useState('');
  const [sending, setSending] = useState(null);
  const pics = useChatPictures({ disabled: busy || disabled });
  const list = useRef(null);
  const shown = sending ? [...chat, { role: 'teacher', text: sending.text, pictures: sending.pictures }] : chat;
  const wordless = !text.trim() && pics.ids.length > 0;

  useEffect(() => {
    const el = list.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [shown.length, busy]);

  async function send(event) {
    event?.preventDefault?.();
    const message = text.trim();
    if (!canSend(message, pics.pictures, { wordsNeeded: true }) || busy || disabled) return;
    const taken = pics.take();
    setText(''); setSending({ text: message, pictures: taken.ids });
    const ok = await onSend(message, taken.ids);
    setSending(null);
    if (ok === 'words') pics.putBack(taken);
    else if (ok) pics.done(taken);
    else { setText(message); pics.putBack(taken); }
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
              <div className="max-w-[80%] rounded-xl px-3 py-2 text-[13px]"
                style={entry.role === 'teacher'
                  ? { background: 'var(--coral)', color: 'white' }
                  : { background: 'var(--cream)', color: 'var(--text-dark)', border: '1px solid var(--border)' }}>
                {entry.role === 'teacher' && <ChatPictures ids={entry.pictures} />}
                <span>{entry.text}</span>
              </div>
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

      <form onSubmit={send} className={`rounded-xl${pics.dropping ? ' chat-dropping' : ''}`} {...pics.drop}>
        <PictureTray pics={pics} disabled={busy || disabled} />
        <div className="flex flex-wrap gap-2">
          <label htmlFor={id} className="sr-only">{title}</label>
          <input id={id} value={text} maxLength={600} disabled={busy || disabled} onChange={e => setText(e.target.value)} placeholder={placeholder}
            {...pics.paste}
            className="flex-1 min-w-[180px] rounded-xl px-3 py-2.5 text-[13px]"
            style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }} />
          <AttachPicture pics={pics} disabled={busy || disabled} />
          <button type="submit" disabled={busy || disabled || !canSend(text, pics.pictures, { wordsNeeded: true })}
            className="action-primary inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl text-sm font-bold">
            <Send className="w-4 h-4" /> Send
          </button>
        </div>
      </form>
      <div aria-live="polite">{feedback}</div>
      {wordless
        ? <p className="text-[12px] mt-2 font-bold" role="status" style={{ color: 'var(--text-mid)' }}>{NEEDS_WORDS} For example “make the first day’s worksheet like this”.</p>
        : hint && <p className="text-[12px] mt-2" style={{ color: 'var(--text-light)' }}>{hint} You can attach a picture, a PDF or a Word file to show what you mean.</p>}
    </div>
  );
}
