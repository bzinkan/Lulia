'use client';
// The comment on a student's report for the term. The teacher writes it, or asks Lulia to draft one
// from the term's grades, the standards and what the student had trouble with, then edits and saves
// it. Nothing Lulia drafts is kept until the teacher saves; the student's name never goes to the AI.
// A class can turn the suggestions off in the gradebook's settings.
import { useEffect, useState } from 'react';
import { Loader2, Sparkles } from 'lucide-react';
import { apiFetch } from '@/lib/api';

const pill = 'px-3 py-1.5 rounded-xl text-[12px] font-extrabold inline-flex items-center gap-1.5';
const quiet = { background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' };

function problem(e, fallback) {
  try {
    const detail = JSON.parse(String(e?.message || '').replace(/^API \d+: /, ''))?.detail;
    if (typeof detail === 'string') return detail;
  } catch { /* not JSON */ }
  return fallback;
}

export default function StudentComment({ heading, classId, studentId, termId, saved, suggest, onSaved, onUnsaved }) {
  const [text, setText] = useState(saved?.body || '');
  const [fromLulia, setFromLulia] = useState(Boolean(saved?.suggested));
  const [busy, setBusy] = useState(null);           // 'suggest' | 'save'
  const [note, setNote] = useState(null);
  const [error, setError] = useState(null);
  const url = `/api/v1/gradebook/classes/${classId}/students/${studentId}`;

  // Another student or term starts afresh; the teacher's own save keeps its "Saved." line.
  useEffect(() => { setNote(null); setError(null); }, [studentId, termId]);
  useEffect(() => { setText(saved?.body || ''); setFromLulia(Boolean(saved?.suggested)); },
    [saved?.body, saved?.suggested, studentId, termId]);

  const changed = text.trim() !== (saved?.body || '').trim();
  useEffect(() => { onUnsaved?.(changed); }, [changed]); // eslint-disable-line react-hooks/exhaustive-deps

  async function draft() {
    setBusy('suggest'); setError(null); setNote(null);
    try {
      const r = await apiFetch(`${url}/comment/suggest`, { method: 'POST', body: JSON.stringify({ term_id: termId }) });
      setText(r.body || '');
      setFromLulia(true);
      setNote(r.written_by === 'lulia' ? 'Lulia drafted this from the grades. Edit it, then save.'
        : 'Written from the grades. Edit it, then save.');
    } catch (e) { setError(problem(e, 'Lulia could not draft a comment. Try again, or write your own.')); }
    setBusy(null);
  }

  async function save() {
    setBusy('save'); setError(null);
    try {
      const r = await apiFetch(`${url}/comment`, {
        method: 'PUT', body: JSON.stringify({ term_id: termId, body: text, suggested: fromLulia && Boolean(text.trim()) }),
      });
      setNote(r.comment ? 'Saved.' : 'Comment removed.');
      onSaved(r.comment);
    } catch (e) { setError(problem(e, 'The comment could not be saved. Try again.')); }
    setBusy(null);
  }

  return (
    <>
      {/* With no comment, the heading stays on the screen and off the printed report. */}
      <div className={`${heading}${text.trim() ? '' : ' gb-noprint'}`} style={{ color: 'var(--text-light)' }}>Comment</div>
      <textarea value={text} onChange={(e) => { setText(e.target.value); setNote(null); }} rows={4} maxLength={2000}
        placeholder={suggest ? 'Write a comment, or let Lulia suggest one.' : 'Write a comment for this report.'}
        aria-label="Report comment" className="gb-noprint w-full px-3 py-2 rounded-xl text-[13px] leading-snug outline-none"
        style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }} />
      {text.trim() && <p className="hidden print:block text-[13px] leading-snug" style={{ color: 'var(--text-dark)' }}>{text.trim()}</p>}
      <div className="gb-noprint flex flex-wrap items-center gap-1.5 mt-1.5">
        {suggest && (
          <button type="button" disabled={Boolean(busy)} onClick={draft} className={pill} style={quiet}>
            {busy === 'suggest' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
            {text.trim() ? 'Suggest another' : 'Suggest a comment'}
          </button>
        )}
        <button type="button" disabled={Boolean(busy) || !changed} onClick={save} className={`${pill} action-primary`}>
          {busy === 'save' && <Loader2 className="w-3.5 h-3.5 animate-spin" />}Save comment
        </button>
        {note && <span className="text-[11.5px]" style={{ color: 'var(--text-light)' }}>{note}</span>}
      </div>
      {error && <p className="gb-noprint text-[12px] mt-1" style={{ color: 'var(--red)' }}>{error}</p>}
    </>
  );
}
