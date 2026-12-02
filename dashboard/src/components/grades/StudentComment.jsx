'use client';
import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, Loader2, MessageSquarePlus, Sparkles, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { COMMENT_MAX, SAVE_AFTER_MS, commentLabel, commentToSave, draftNote } from '@/lib/studentComments.mjs';

const field = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };
const quietBtn = {
  border: '1px solid var(--border)', background: 'white', color: 'var(--text-mid)', borderRadius: 8,
  padding: '3px 8px', fontSize: 12, fontWeight: 700,
};

/**
 * The comment the student will read for one answer (Phase 137). Closed until there is one or the teacher opens it;
 * it saves as they type, and an empty box is no comment.
 */
export function StudentComment({ grade, onError }) {
  const [text, setText] = useState(grade.comment || '');
  const [open, setOpen] = useState(Boolean(grade.comment));
  const [by, setBy] = useState(grade.comment_by);
  const [stale, setStale] = useState(Boolean(grade.comment_stale));
  const [state, setState] = useState(null);           // 'saving' | 'saved'
  const saved = useRef(grade.comment || '');
  const latest = useRef(text);
  const timer = useRef(null);
  const focused = useRef(false);

  useEffect(() => {                                    // a reload (a draft, a changed mark) while the box is not in use
    if (focused.current || timer.current) return;
    setText(grade.comment || '');
    latest.current = grade.comment || '';
    saved.current = grade.comment || '';
    setBy(grade.comment_by);
    setStale(Boolean(grade.comment_stale));
    setOpen(Boolean(grade.comment));
  }, [grade.comment, grade.comment_by, grade.comment_stale]);

  async function put(value) {
    setState('saving');
    try {
      const r = await apiFetch(`/api/v1/grades/${grade.grade_id}/comment`, { method: 'PUT', body: JSON.stringify({ comment: value }) });
      saved.current = r.comment || '';
      setBy(r.comment_by);
      setStale(Boolean(r.comment_stale));
      setState('saved');
    } catch (e) {
      setState(null);
      onError?.(String(e?.message || e));
    }
  }

  function flush() {
    if (timer.current) { clearTimeout(timer.current); timer.current = null; }
    const value = commentToSave(latest.current, saved.current);
    if (value !== null) put(value);
  }

  useEffect(() => () => flush(), []);                  // eslint-disable-line react-hooks/exhaustive-deps -- leaving the paper saves what was typed

  function change(value) {
    const next = value.slice(0, COMMENT_MAX);
    setText(next);
    latest.current = next;
    setState(null);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => { timer.current = null; flush(); }, SAVE_AFTER_MS);
  }

  function clear() {
    if (timer.current) { clearTimeout(timer.current); timer.current = null; }
    setText(''); latest.current = '';
    setOpen(false);
    if (saved.current) put('');
  }

  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className="mt-2 inline-flex items-center gap-1 text-[12px] font-bold" style={{ color: 'var(--teal)' }}>
        <MessageSquarePlus className="w-3.5 h-3.5" aria-hidden /> Comment for the student
      </button>
    );
  }
  return (
    <div className="mt-2 pt-2" style={{ borderTop: '1px dashed var(--border)' }}>
      <div className="flex items-center gap-2 mb-1">
        <span className="text-[11.5px] font-bold uppercase tracking-wide" style={{ color: 'var(--text-light)' }}>For the student</span>
        {text && <span className="text-[11.5px]" style={{ color: by === 'lulia' ? 'var(--teal)' : 'var(--text-light)' }}>{commentLabel(by)}</span>}
        <span className="ml-auto text-[11.5px]" style={{ color: 'var(--text-light)' }} aria-live="polite">
          {state === 'saving' ? 'Saving…' : state === 'saved' ? 'Saved' : ''}
        </span>
        <button type="button" aria-label={`Remove the comment for question ${grade.question_number}`} title="Remove the comment" onClick={clear} style={{ color: 'var(--text-light)' }}>
          <X className="w-3.5 h-3.5" />
        </button>
      </div>
      <textarea
        aria-label={`Comment for the student on question ${grade.question_number}`}
        value={text} rows={2} maxLength={COMMENT_MAX} placeholder="Write a comment for the student, or leave it empty."
        onChange={(e) => change(e.target.value)}
        onFocus={() => { focused.current = true; }}
        onBlur={() => { focused.current = false; flush(); }}
        className="w-full rounded-lg px-2.5 py-1.5 text-[13px] outline-none resize-y" style={field}
      />
      {stale && text && (
        <p className="text-[12px] mt-1 flex items-center gap-1.5" style={{ color: 'var(--text-mid)' }}>
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--amber)' }} aria-hidden />
          The mark changed after this was written.
          <button type="button" style={quietBtn} onClick={() => put(text)}>It still fits</button>
        </p>
      )}
    </div>
  );
}

/**
 * Over the questions: Draft comments for this sheet's papers in this class, and the class's switch.
 * Drafting is one AI call on the teacher's tap; it fills only empty boxes.
 */
export function CommentsBar({ comments, submissionId, papers, onDrafted, onError }) {
  const [busy, setBusy] = useState(null);
  const [note, setNote] = useState(null);

  async function draft() {
    setBusy('draft'); setNote(null);
    try {
      const r = await apiFetch(`/api/v1/submissions/${submissionId}/comments/draft`, { method: 'POST' });
      setNote(draftNote(r));
      await onDrafted();
    } catch (e) { onError?.(String(e?.message || e)); }
    setBusy(null);
  }

  async function turn(on) {
    if (!comments?.class_id) return;
    setBusy('switch'); setNote(null);
    try {
      await apiFetch(`/api/v1/gradebook/classes/${comments.class_id}/paper-comments`, { method: 'PUT', body: JSON.stringify({ on }) });
      await onDrafted();
    } catch (e) { onError?.(String(e?.message || e)); }
    setBusy(null);
  }

  if (!comments) return null;
  if (!comments.on) {
    return (
      <p className="text-[12.5px] px-1 flex items-center gap-2" style={{ color: 'var(--text-light)' }}>
        Comments for students are off for this class.
        {comments.class_id && (
          <button type="button" disabled={!!busy} style={quietBtn} onClick={() => turn(true)}>Turn on</button>
        )}
      </p>
    );
  }
  return (
    <div className="px-3.5 py-2.5 rounded-xl text-[12.5px]" style={{ background: 'rgba(78,140,150,0.08)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" disabled={!!busy} onClick={draft} className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-[12.5px] font-bold disabled:opacity-50" style={{ background: 'white', border: '1px solid var(--teal)', color: 'var(--teal)' }}>
          {busy === 'draft' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
          {busy === 'draft' ? 'Drafting… about 15 seconds' : 'Draft comments'}
        </button>
        <span className="flex-1 min-w-[180px]">
          Lulia writes one for each wrong or part-credit answer on {papers > 1 ? `these ${papers} papers` : 'this paper'}. Empty boxes only; edit or clear any.
        </span>
        {comments.class_id && (
          <button type="button" disabled={!!busy} style={quietBtn} onClick={() => turn(false)} title="No comment boxes and no drafts for this class">No comments</button>
        )}
      </div>
      {note && <p className="mt-1.5 font-semibold" style={{ color: 'var(--green-text)' }}>{note}</p>}
    </div>
  );
}
