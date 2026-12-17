'use client';
import GoogleIcon from '@/components/GoogleIcon';
import { googleProductForUrl } from '@/lib/googleProducts.mjs';
import { useEffect, useRef, useState } from 'react';
import { useChangedSince, useCloseGuard } from '@/components/CloseGuard';
import { hasEntries } from '@/lib/closeGuard.mjs';
import Link from 'next/link';
import { ExternalLink, Loader2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import {
  CATEGORY_LABELS, CATEGORY_ORDER, asideScore, cellText, columnType, copyScores, googleFileName, markedLine, scoreStep, shortDate, teacherMarkWords,
} from '@/lib/gradebook.mjs';
import { allowedGoogleUrl } from '@/lib/integrationHandoff.mjs';
import { summaryAddress } from '@/lib/classSummary.mjs';
import { firstName } from '@/lib/printChoices.mjs';

const input = 'w-full px-3 py-2 rounded-xl text-[13px] outline-none';
const inputStyle = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };
const pill = 'px-3 py-1.5 rounded-xl text-[12px] font-extrabold';
const quiet = { background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' };

function problem(e) {
  const text = String(e?.message || e || '');
  try {
    const body = JSON.parse(text.replace(/^API \d+: /, ''));
    const detail = body?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg.replace(/^Value error, /, '');
  } catch { /* not JSON */ }
  return 'That could not be saved. Try again.';
}

function Modal({ title, subtitle, onClose, children, footer }) {
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={onClose}>
      <div className="rounded-card w-full max-w-md mx-4 max-h-[90vh] overflow-hidden flex flex-col"
        style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
        onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label={title}>
        <div className="px-5 pt-5 pb-3 flex items-start justify-between gap-3">
          <div>
            <h3 className="font-serif text-[20px] leading-tight" style={{ color: 'var(--text-dark)' }}>{title}</h3>
            {subtitle && <p className="text-[12px] mt-0.5" style={{ color: 'var(--text-light)' }}>{subtitle}</p>}
          </div>
          <button type="button" onClick={onClose} aria-label="Close" style={{ color: 'var(--text-light)' }}><X className="w-5 h-5" /></button>
        </div>
        <div className="flex-1 overflow-y-auto px-5 pb-4">{children}</div>
        {footer && <div className="px-5 py-4 flex items-center gap-2" style={{ borderTop: '1px solid var(--border)' }}>{footer}</div>}
      </div>
    </div>
  );
}

function Footer({ onClose, onSave, saving, label = 'Save' }) {
  return (
    <>
      <button type="button" onClick={onClose} className="ml-auto px-4 py-2 rounded-xl text-[13px] font-semibold"
        style={{ color: 'var(--text-mid)', border: '1px solid var(--border)', background: 'var(--warm-card)' }}>Cancel</button>
      <button type="button" onClick={onSave} disabled={saving}
        className="action-primary px-4 py-2 rounded-xl text-[13px] font-semibold flex items-center gap-2">
        {saving && <Loader2 className="w-4 h-4 animate-spin" />} {label}
      </button>
    </>
  );
}

function Problem({ text }) {
  if (!text) return null;
  return <p className="mt-2 p-2.5 rounded-lg text-[12px]" style={{ background: 'rgba(239,68,68,0.08)', border: '1px solid #EF4444', color: '#B91C1C' }}>{text}</p>;
}

function placeAt(rect, width = 320) {
  if (!rect || typeof window === 'undefined') return { top: 120, left: 120 };
  const left = Math.max(8, Math.min(rect.left - 40, window.innerWidth - width - 8));
  if (rect.bottom + 320 > window.innerHeight && rect.top > 340) return { bottom: window.innerHeight - rect.top + 6, left };
  return { top: rect.bottom + 6, left };
}

/** Ask before closing if the teacher has unsaved changes. */
function Floating({ rect, onClose, children, closeLabel, width = 320, unsaved = false, what = '' }) {
  const { requestClose, guard } = useCloseGuard(unsaved, onClose, { what });
  useEffect(() => {
    function onKey(e) { if (e.key === 'Escape') requestClose(); }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [requestClose]);
  return (
    <>
      <div className="fixed inset-0 z-40" onClick={requestClose} />
      <div className="fixed z-50 rounded-2xl px-4 py-3.5" role="dialog"
        style={{ ...placeAt(rect, width), width, background: 'white', border: '1px solid var(--border)', boxShadow: '0 12px 36px rgba(60,40,20,.18)' }}>
        {closeLabel && (
          <button type="button" onClick={requestClose} aria-label={closeLabel}
            className="absolute right-2 top-2 grid h-8 w-8 place-items-center rounded-lg text-[var(--text-mid)] hover:bg-[var(--cream)] hover:text-[var(--coral)]">
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        )}
        {children}
        {guard}
      </div>
    </>
  );
}

const STATE_WORDS = {
  approved: 'Approved. It counts.',
  ready: 'Draft: Lulia marked it. Approve it in Review and it counts.',
  needs_you: 'Waiting for you in Review.',
  typed: 'You typed this score.',
  excused: 'Excused. It does not count.',
  turned_in: 'Turned in on Classroom, not graded yet. Grade it from Classroom.',
  empty: 'Nothing yet.',
};

/** One cell: what a paper's marks say, or a score to type, an excuse, a missing mark. */
export function CellPopover({ classId, student, column, cell, rect, onClose, onSaved, onNext, onToast, onPrint, hasNext = true }) {
  const [review, setReview] = useState(null);
  const [reviewFailed, setReviewFailed] = useState(false);
  const [points, setPoints] = useState(cell?.state === 'typed' ? String(cell.earned ?? '') : '');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const paperId = cell?.submission_id;
  // The student's own Google file (Phase 149): stored with a paper graded from Classroom, else asked of Classroom.
  const storedFile = cell?.file_url || cell?.set_aside?.file_url;
  const askClassroom = Boolean(column.classroom && column.assignment_id && !storedFile && !paperId);
  const [copy, setCopy] = useState(null);
  const scoreBox = useRef(null);
  const nextButton = useRef(null);

  // The box is ready to type in as soon as the popover opens, and again on the next student, so a
  // teacher goes down a column with the keyboard alone: a score, Enter (or Tab, Enter), the next.
  useEffect(() => {
    const box = scoreBox.current;
    if (box) { box.focus(); box.select(); } else nextButton.current?.focus();
  }, [student.student_id, column.key]);

  useEffect(() => {
    setReview(null); setReviewFailed(false); setError(null);
    setPoints(cell?.state === 'typed' ? String(cell.earned ?? '') : '');
    if (!paperId) return undefined;
    let live = true;
    // Without this the popover turned its wheel for ever when the marks did not load (Phase 141).
    apiFetch(`/api/v1/submissions/${paperId}/review`).then((r) => { if (live) setReview(r); }).catch(() => { if (live) setReviewFailed(true); });
    return () => { live = false; };
  }, [paperId, student.student_id, column.key]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    setCopy(null);
    if (!askClassroom) return undefined;
    let live = true;
    setCopy({ loading: true });
    const query = new URLSearchParams({ class_id: classId, assignment_id: column.assignment_id, student_id: student.student_id });
    apiFetch(`/api/v1/integrations/google/classroom/work/student-copy?${query}`)
      .then((r) => { if (live) setCopy(r); })
      .catch(() => { if (live) setCopy({ failed: true }); });
    return () => { live = false; };
  }, [askClassroom, classId, column.assignment_id, student.student_id]);

  async function mark(status, value) {
    setSaving(true); setError(null);
    try {
      await apiFetch(`/api/v1/gradebook/classes/${classId}/marks`, {
        method: 'PUT', body: JSON.stringify({ column: column.key, student_id: student.student_id, status, points: value ?? null }),
      });
      await onSaved();
      return true;
    } catch (e) {
      setError(problem(e));
      return false;
    } finally {
      setSaving(false);
    }
  }

  // Missing, Excuse and Clear leave nothing to type: save, close, and say what was kept.
  async function markAndClose(status) {
    const line = markedLine(status, student, column, cell);
    if (await mark(status)) {
      onClose();
      if (line) onToast?.(line);
    }
  }

  // Nothing typed, or the score already there: Save moves on and changes nothing.
  async function saveScore() {
    const step = scoreStep(points, cell);
    if (step === 'invalid') { setError('Type the points, for example 8.'); return; }
    if (step === 'next') { onNext(); return; }
    if (await mark('score', Number(points))) onNext();
  }

  const state = cell?.state || 'empty';
  const words = teacherMarkWords(cell, column) ?? STATE_WORDS[state];
  // A paper Lulia graded that the teacher typed over or marked missing (Phase 149): clearing counts it again.
  const setAside = ['typed', 'missing'].includes(state) ? cell.set_aside : null;
  const marked = (review?.grades || []).filter((g) => Number(g.points_earned ?? 0) < Number(g.points_possible ?? 0));
  const undo = state === 'typed' || state === 'excused' || (state === 'missing' && !cell.auto);
  const outOf = column.possible ?? cell?.possible;
  const fileUrl = allowedGoogleUrl(storedFile || copy?.url);
  const classroomUrl = !fileUrl && allowedGoogleUrl(copy?.classroom_url);
  const fileLink = fileUrl ? (
    <a href={fileUrl} target="_blank" rel="noreferrer" className={`${pill} inline-flex items-center gap-1`} style={quiet}>
      <GoogleIcon product={googleProductForUrl(fileUrl)} size={16} /> Open their {fileUrl.includes('#response=') ? 'response' : googleFileName(fileUrl)} <ExternalLink className="w-3 h-3" aria-hidden />
    </a>
  ) : classroomUrl ? (
    <a href={classroomUrl} target="_blank" rel="noreferrer" className={`${pill} inline-flex items-center gap-1`} style={quiet}>
      <GoogleIcon product="classroom" size={16} /> Open in Classroom <ExternalLink className="w-3 h-3" aria-hidden />
    </a>
  ) : null;
  const copyNote = !askClassroom || !copy ? null
    : copy.loading ? 'Finding their copy in Classroom…'
      : copy.failed ? 'Classroom did not answer, so there is no link to their copy.'
        : copy.status === 'not_in_course' ? 'Lulia did not find this student in the Classroom course.'
          : copy.kind === 'form' ? (copy.status === 'found' ? 'Their response is in, not graded yet.'
            : copy.status === 'unplaced' ? 'No response with this name yet, and Lulia cannot place every response. Check them on Grade from Classroom.'
              : copy.turned_in ? 'Turned in on Classroom, but the Form has no response with this name.' : 'No response to the Form yet.')
          : copy.status === 'no_copy' ? 'Classroom has no copy for this student yet.'
            : copy.turned_in ? 'Turned in on Classroom, not graded yet.'
              : 'Not turned in on Classroom yet. Grade from Classroom can still grade their copy.';
  const moveOn = hasNext ? 'Next' : 'Done';
  const saveLabel = scoreStep(points, cell) === 'next' ? moveOn : 'Save';
  const scoreForm = (placeholder) => (
    <form className="flex items-center gap-2 mt-1" onSubmit={(e) => { e.preventDefault(); saveScore(); }}>
      <input ref={scoreBox} inputMode="decimal" value={points} onChange={(e) => setPoints(e.target.value)} aria-label="Points"
        placeholder={placeholder} className={`${input} max-w-[110px]`} style={inputStyle} />
      {outOf ? <span className="text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>/ {outOf}</span> : null}
      <button type="submit" disabled={saving} className={`${pill} action-primary ml-auto`}>
        {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : saveLabel}
      </button>
    </form>
  );

  return (
    <Floating rect={rect} onClose={onClose} closeLabel="Close grade details"
      unsaved={!saving && scoreStep(points, cell) !== 'next'} what="the score you typed">
      <h4 className="pr-8 break-words text-[14px] font-extrabold" style={{ color: 'var(--text-dark)' }}>{student.name} · {column.title}</h4>
      <p className="text-[12px] mt-0.5 mb-2" style={{ color: 'var(--text-mid)' }}>
        {cell?.earned != null && ['approved', 'ready', 'needs_you'].includes(state) ? `${cellText(cell, column).replace('/', ' of ')} · ` : ''}{words}
      </p>
      {copyNote && <p className="text-[11.5px] -mt-1 mb-2" style={{ color: 'var(--text-light)' }}>{copyNote}</p>}
      {paperId ? (
        <>
          {review?.trouble?.lost > 0 && <TroubleNote trouble={review.trouble} />}
          {reviewFailed ? (
            <p role="alert" className="text-[12px] mb-1" style={{ color: '#C2412D' }}>This paper&apos;s marks didn&apos;t load. Open the paper to see them.</p>
          ) : !review ? <Loader2 className="w-4 h-4 animate-spin my-2" style={{ color: 'var(--text-light)' }} /> : marked.length === 0 ? (
            <p className="text-[12px] mb-1" style={{ color: 'var(--text-mid)' }}>Every question got full marks.</p>
          ) : marked.slice(0, 6).map((g) => (
            <div key={g.grade_id} className="flex justify-between gap-3 text-[12px] py-1.5" style={{ borderTop: '1px solid #F1E8DC' }}>
              <span className="min-w-0 truncate" style={{ color: 'var(--text-dark)' }}>
                Q{g.question_number} · {g.student_response ? `wrote ${g.student_response}` : 'left blank'}{g.correct_answer ? `, key ${g.correct_answer}` : ''}
              </span>
              <b className="whitespace-nowrap" style={{ color: '#C2412D' }}>{Number(g.points_earned ?? 0)} of {Number(g.points_possible ?? 0)}</b>
            </div>
          ))}
          {marked.length > 6 && <p className="text-[11.5px] mt-1" style={{ color: 'var(--text-light)' }}>and {marked.length - 6} more</p>}
          <p className="text-[11.5px] font-bold mt-2.5" style={{ color: 'var(--text-dark)' }}>Give a different score</p>
          {scoreForm('Your score')}
          <p className="text-[11px] mt-1" style={{ color: 'var(--text-light)' }}>
            It counts instead of Lulia&apos;s marks. The paper stays as it is. Leave it empty to keep the paper&apos;s score.
          </p>
          <div className="flex flex-wrap gap-1.5 mt-2.5">
            <Link href={`/grades/${paperId}`} className={`${pill} action-primary`}>Open paper</Link>
            <button type="button" disabled={saving} onClick={() => markAndClose('excused')} className={pill} style={quiet}>Excuse</button>
            <button type="button" disabled={saving} onClick={() => markAndClose('missing')} className={pill} style={quiet}>Mark missing</button>
            {fileLink}
          </div>
        </>
      ) : state === 'excused' ? (
        <div className="flex flex-wrap gap-1.5 mt-1">
          <button type="button" disabled={saving} onClick={() => markAndClose('clear')} className={`${pill} action-primary`}>Undo the excuse</button>
          <button ref={nextButton} type="button" onClick={onNext} className={pill} style={quiet}>{moveOn}</button>
        </div>
      ) : (
        <>
          {scoreForm('Points')}
          <p className="text-[11px] mt-1.5" style={{ color: 'var(--text-light)' }}>Enter saves and opens the next student. With nothing typed, it just moves on.</p>
          <div className="flex flex-wrap gap-1.5 mt-2">
            <button type="button" disabled={saving} onClick={() => markAndClose('excused')} className={pill} style={quiet}>Excuse</button>
            {state !== 'missing' && <button type="button" disabled={saving} onClick={() => markAndClose('missing')} className={pill} style={quiet}>Mark missing</button>}
            {undo && (
              <button type="button" disabled={saving} onClick={() => markAndClose('clear')} className={pill} style={quiet}>
                {setAside ? `Use the paper's score${asideScore(cell, column) ? ` (${asideScore(cell, column)})` : ''}` : 'Clear'}
              </button>
            )}
            {setAside?.submission_id && <Link href={`/grades/${setAside.submission_id}`} className={pill} style={quiet}>Open paper</Link>}
            {fileLink}
            {column.kind === 'sheet' && column.assignment_id && !column.classroom && onPrint && (
              <button type="button" onClick={() => { onClose(); onPrint(student, column); }} className={pill} style={quiet}>
                Print a copy for {firstName(student.name)}
              </button>
            )}
            {column.kind === 'sheet' && column.assignment_id && (
              <Link href={`/assignments/${column.assignment_id}`} className={pill} style={quiet}>Open the sheet</Link>
            )}
          </div>
        </>
      )}
      <Problem text={error} />
    </Floating>
  );
}

/** What a student had trouble with on one paper, written by code from its marks. For the teacher only. */
export function TroubleNote({ trouble, compact = false }) {
  if (!trouble?.sentence) return null;
  const focus = trouble.focus;
  return (
    <div className={compact ? 'text-[11.5px] mt-0.5' : 'text-[12px] mb-2 rounded-[10px] px-2.5 py-2'}
      style={compact ? { color: 'var(--text-mid)' } : { background: '#FFF6DD', color: 'var(--text-dark)' }}>
      {!compact && <b className="block text-[10.5px] font-extrabold uppercase tracking-wider mb-0.5" style={{ color: '#8A6515' }}>Had trouble with · teacher only</b>}
      {trouble.sentence}
      {focus?.words && !compact && <span className="block mt-0.5" style={{ color: 'var(--text-mid)' }}>{focus.code}: {focus.words}</span>}
    </div>
  );
}

/** A column's menu: open it, send its scores, edit its settings, hide or delete it. */
export function ColumnMenu({ classId, column, students, rect, onClose, onSaved, onToast, onSchool, onClassEdit }) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [possible, setPossible] = useState(column.possible ? String(column.possible) : '');
  const [label] = columnType(column);
  const url = `/api/v1/gradebook/classes/${classId}/columns/${encodeURIComponent(column.key)}`;

  async function change(body) {
    setSaving(true); setError(null);
    try {
      await apiFetch(url, { method: 'PATCH', body: JSON.stringify(body) });
      await onSaved();
      return true;
    } catch (e) {
      setError(problem(e));
      return false;
    } finally {
      setSaving(false);
    }
  }

  async function savePoints(value) {
    if (value !== null && (!Number.isFinite(value) || value <= 0)) {
      setError('Enter a number greater than 0.');
      return;
    }
    if (await change({ points_possible: value })) {
      onClose();
      onToast(value === null ? 'Original points restored.' : `Points possible set to ${value}.`);
    }
  }

  async function remove() {
    setSaving(true); setError(null);
    try {
      await apiFetch(url, { method: 'DELETE' });
      await onSaved();
      onClose();
    } catch (e) { setError(problem(e)); setSaving(false); }
  }

  async function copy() {
    const text = copyScores(students, column);
    try {
      await navigator.clipboard.writeText(text);
      const n = text.split('\n').filter(Boolean).length;
      onToast(`Copied ${n} ${n === 1 ? 'score' : 'scores'} in class-number order. Paste them into your school's gradebook.`);
      onClose();
    } catch { setError('Your browser would not copy. Try again.'); }
  }

  return (
    <Floating rect={rect} onClose={onClose} width={300}
      unsaved={!saving && possible.trim() !== (column.possible ? String(column.possible) : '')} what="the points you typed">
      <h4 className="text-[14px] font-extrabold" style={{ color: 'var(--text-dark)' }}>{column.title}</h4>
      <p className="text-[12px] mb-2.5" style={{ color: 'var(--text-mid)' }}>
        {[label, shortDate(column.date), column.possible ? `${column.possible} pts` : null].filter(Boolean).join(' · ')}
      </p>
      <div className="flex flex-wrap gap-1.5 mb-3">
        {onClassEdit && <button type="button" onClick={() => onClassEdit(column)} className={`${pill} action-primary`}>Edit grades for the class</button>}
        {column.kind === 'sheet' && <Link href={`/assignments/${column.assignment_id}`} className={pill} style={quiet}>Open the sheet</Link>}
        {column.kind === 'sheet' && column.has_item_marks && (
          <Link href={summaryAddress(column.assignment_id)} className={pill} style={quiet}>How the class did</Link>
        )}
        {onSchool ? <button type="button" onClick={() => onSchool(column)} className={pill} style={quiet}>Send to school gradebook</button>
          : <button type="button" onClick={copy} className={pill} style={quiet}>Copy scores</button>}
      </div>
      <label className="block text-[11px] font-bold mb-1" style={{ color: 'var(--text-light)' }}>Kind of work</label>
      <select value={column.category} disabled={saving} onChange={(e) => change({ category: e.target.value })}
        className={input} style={inputStyle}>
        {CATEGORY_ORDER.map((c) => <option key={c} value={c}>{CATEGORY_LABELS[c]}</option>)}
      </select>
      <form className="mt-2.5" onSubmit={(e) => { e.preventDefault(); savePoints(Number(possible)); }}>
        <div className="flex items-end gap-2">
          <label className="block text-[11px] font-bold flex-1" style={{ color: 'var(--text-light)' }}>
            Points possible
            <input inputMode="decimal" value={possible} disabled={saving}
              onChange={(e) => setPossible(e.target.value)} className={`${input} mt-1 focus-visible:ring-2 focus-visible:ring-[var(--coral)]`} style={inputStyle} />
          </label>
          <button type="submit" disabled={saving} className={`${pill} action-primary`}>Save points</button>
        </div>
        {column.kind === 'sheet' && (
          <p className="mt-1 text-[11px]" style={{ color: 'var(--text-mid)' }}>Paper scores keep their percentage.</p>
        )}
        {column.possible_override != null && (
          <button type="button" disabled={saving} onClick={() => savePoints(null)} className="mt-1 text-[11px] font-bold hover:underline"
            style={{ color: 'var(--coral)' }}>Restore original points</button>
        )}
      </form>
      <div className="flex flex-wrap gap-1.5 mt-3">
        {column.kind === 'sheet' ? (
          <button type="button" disabled={saving} onClick={() => change({ hidden: !column.hidden })} className={pill} style={quiet}>
            {column.hidden ? 'Show it again' : 'Hide from the gradebook'}
          </button>
        ) : confirmDelete ? (
          <button type="button" disabled={saving} onClick={remove} className={pill}
            style={{ background: '#C2412D', color: 'white', border: '1px solid #C2412D' }}>Delete it and its scores</button>
        ) : (
          <button type="button" onClick={() => setConfirmDelete(true)} className={pill} style={quiet}>Delete column</button>
        )}
      </div>
      {saving && <Loader2 className="w-4 h-4 animate-spin mt-2" style={{ color: 'var(--text-light)' }} />}
      <Problem text={error} />
    </Floating>
  );
}

/** What counts: every point the same, or weights by kind of work; exit tickets; missing work. */
export function SettingsModal({ classId, settings, onClose, onSaved }) {
  const [weighted, setWeighted] = useState(settings.weighted);
  const [weights, setWeights] = useState(() => Object.fromEntries(CATEGORY_ORDER.map((c) => [c, String(Math.round(settings.weights[c] ?? 0))])));
  const [exitTickets, setExitTickets] = useState(settings.exit_tickets_count);
  const [missingZero, setMissingZero] = useState(settings.missing_counts_zero);
  const [suggest, setSuggest] = useState(settings.suggest_comments !== false);
  const [paperComments, setPaperComments] = useState(settings.paper_comments !== false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const total = CATEGORY_ORDER.reduce((n, c) => n + (Number(weights[c]) || 0), 0);
  const unsaved = useChangedSince({ weighted, weights, exitTickets, missingZero, suggest, paperComments });
  const { requestClose, guard } = useCloseGuard(unsaved, onClose, { what: 'your change to what counts' });

  async function save() {
    setSaving(true); setError(null);
    try {
      await apiFetch(`/api/v1/gradebook/classes/${classId}/settings`, {
        method: 'PUT',
        body: JSON.stringify({
          weighted, exit_tickets_count: exitTickets, missing_counts_zero: missingZero, suggest_comments: suggest,
          paper_comments: paperComments,
          weights: Object.fromEntries(CATEGORY_ORDER.map((c) => [c, Number(weights[c]) || 0])),
        }),
      });
      await onSaved();
      onClose();
    } catch (e) { setError(problem(e)); }
    setSaving(false);
  }

  const choice = (on) => ({ background: on ? 'rgba(216,108,82,0.1)' : 'white', border: `1px solid ${on ? 'var(--coral)' : 'var(--border)'}` });
  return (
    <Modal title="What counts toward the grade" subtitle="For this class. Drafts never count; approve them in Review." onClose={requestClose}
      footer={<Footer onClose={requestClose} onSave={save} saving={saving} />}>
      {guard}
      <div className="grid gap-2">
        <button type="button" onClick={() => setWeighted(false)} className="text-left p-3 rounded-xl" style={choice(!weighted)}>
          <b className="block text-[13px]" style={{ color: 'var(--text-dark)' }}>Every point counts the same</b>
          <span className="text-[12px]" style={{ color: 'var(--text-mid)' }}>Points earned over points possible. A 40-point test weighs four times a 10-point sheet.</span>
        </button>
        <button type="button" onClick={() => setWeighted(true)} className="text-left p-3 rounded-xl" style={choice(weighted)}>
          <b className="block text-[13px]" style={{ color: 'var(--text-dark)' }}>Weight kinds of work</b>
          <span className="text-[12px]" style={{ color: 'var(--text-mid)' }}>For example tests 40%, quizzes 30%, classwork 30%.</span>
        </button>
      </div>
      {weighted ? (
        <div className="mt-3 grid gap-2">
          {CATEGORY_ORDER.map((c) => (
            <label key={c} className="flex items-center gap-3 text-[13px] font-semibold" style={{ color: 'var(--text-dark)' }}>
              <span className="flex-1">{CATEGORY_LABELS[c]}</span>
              <input inputMode="numeric" value={weights[c]} onChange={(e) => setWeights({ ...weights, [c]: e.target.value.replace(/[^\d.]/g, '') })}
                className={`${input} max-w-[80px] text-right`} style={inputStyle} aria-label={`${CATEGORY_LABELS[c]} weight`} />
              <span>%</span>
            </label>
          ))}
          <p className="text-[12px]" style={{ color: total === 100 ? 'var(--text-mid)' : '#B7791F' }}>
            {total === 100 ? 'Adds up to 100%.' : `Adds up to ${total}%. Lulia scales them, and a kind with no work yet is left out.`}
          </p>
        </div>
      ) : (
        <label className="flex items-center gap-2 mt-3 text-[13px]" style={{ color: 'var(--text-dark)' }}>
          <input type="checkbox" checked={exitTickets} onChange={(e) => setExitTickets(e.target.checked)} />
          Exit tickets and warm-ups count toward the grade
        </label>
      )}
      <label className="flex items-center gap-2 mt-2 text-[13px]" style={{ color: 'var(--text-dark)' }}>
        <input type="checkbox" checked={missingZero} onChange={(e) => setMissingZero(e.target.checked)} />
        Missing work counts as 0
      </label>
      <label className="flex items-start gap-2 mt-2 text-[13px]" style={{ color: 'var(--text-dark)' }}>
        <input type="checkbox" className="mt-[3px]" checked={suggest} onChange={(e) => setSuggest(e.target.checked)} />
        <span>Lulia suggests a report comment for each student
          <span className="block text-[11.5px]" style={{ color: 'var(--text-light)' }}>You edit it before it is saved. The student&rsquo;s name never goes to the AI.</span>
        </span>
      </label>
      <label className="flex items-start gap-2 mt-2 text-[13px]" style={{ color: 'var(--text-dark)' }}>
        <input type="checkbox" className="mt-[3px]" checked={paperComments} onChange={(e) => setPaperComments(e.target.checked)} />
        <span>Comments for students on marked papers
          <span className="block text-[11.5px]" style={{ color: 'var(--text-light)' }}>A box under each question in Review. Lulia drafts them only when you press Draft comments.</span>
        </span>
      </label>
      <Problem text={error} />
    </Modal>
  );
}

function blankQuarters() {
  return ['Quarter 1', 'Quarter 2', 'Quarter 3', 'Quarter 4'].map((name) => ({ name, start_date: '', end_date: '' }));
}

/** The teacher's quarters or semesters, shared by every class. */
export function TermsModal({ terms, onClose, onSaved }) {
  const [rows, setRows] = useState(() => (terms.length ? terms.map((t) => ({ name: t.name, start_date: t.start_date, end_date: t.end_date })) : blankQuarters()));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const { requestClose, guard } = useCloseGuard(useChangedSince(rows), onClose, { what: 'your quarters' });

  function set(i, field, value) { setRows(rows.map((r, j) => (j === i ? { ...r, [field]: value } : r))); }

  async function save() {
    const filled = rows.filter((r) => r.name.trim() && r.start_date && r.end_date);
    const partial = rows.filter((r) => (r.start_date || r.end_date) && !(r.start_date && r.end_date));
    if (partial.length) { setError(`${partial[0].name || 'A term'} needs both a first and a last day.`); return; }
    setSaving(true); setError(null);
    try {
      const r = await apiFetch('/api/v1/gradebook/terms', { method: 'PUT', body: JSON.stringify({ terms: filled }) });
      onSaved(r.terms);
    } catch (e) { setError(problem(e)); setSaving(false); }
  }

  return (
    <Modal title="Your quarters" subtitle="Every class uses them. The gradebook opens on the one you are in." onClose={requestClose}
      footer={<Footer onClose={requestClose} onSave={save} saving={saving} />}>
      {guard}
      <div className="grid gap-2">
        {rows.map((r, i) => (
          <div key={i} className="grid grid-cols-[1fr_auto] gap-2 items-end p-2.5 rounded-xl" style={{ border: '1px solid var(--border)', background: 'white' }}>
            <input value={r.name} onChange={(e) => set(i, 'name', e.target.value.slice(0, 40))} aria-label="Name"
              className={input} style={inputStyle} />
            <button type="button" onClick={() => setRows(rows.filter((_, j) => j !== i))} aria-label={`Remove ${r.name}`}
              className="p-2" style={{ color: 'var(--text-light)' }}><X className="w-4 h-4" /></button>
            <div className="col-span-2 flex gap-2">
              <label className="flex-1 text-[11px] font-bold" style={{ color: 'var(--text-light)' }}>First day
                <input type="date" value={r.start_date} onChange={(e) => set(i, 'start_date', e.target.value)} className={`${input} mt-1`} style={inputStyle} />
              </label>
              <label className="flex-1 text-[11px] font-bold" style={{ color: 'var(--text-light)' }}>Last day
                <input type="date" value={r.end_date} onChange={(e) => set(i, 'end_date', e.target.value)} className={`${input} mt-1`} style={inputStyle} />
              </label>
            </div>
          </div>
        ))}
      </div>
      {rows.length < 8 && (
        <button type="button" onClick={() => setRows([...rows, { name: `Term ${rows.length + 1}`, start_date: '', end_date: '' }])}
          className="mt-2 text-[12px] font-extrabold" style={{ color: 'var(--coral)' }}>+ Add a term</button>
      )}
      <Problem text={error} />
    </Modal>
  );
}

/** A grade Lulia did not scan: a lab, an IXL score, participation. */
export function AddGradeModal({ classId, onClose, onSaved }) {
  const today = new Date();
  const iso = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState('classwork');
  const [possible, setPossible] = useState('10');
  const [day, setDay] = useState(iso);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const { requestClose, guard } = useCloseGuard(hasEntries(title), onClose, { what: 'this grade' });

  async function save() {
    if (!title.trim()) { setError('Give it a name, for example IXL 6.C.3 or Lab: density.'); return; }
    if (!(Number(possible) > 0)) { setError('Say how many points it is worth.'); return; }
    setSaving(true); setError(null);
    try {
      await apiFetch(`/api/v1/gradebook/classes/${classId}/columns`, {
        method: 'POST', body: JSON.stringify({ title: title.trim(), category, points_possible: Number(possible), due_date: day }),
      });
      onSaved();
    } catch (e) { setError(problem(e)); setSaving(false); }
  }

  return (
    <Modal title="Add a grade" subtitle="For work Lulia did not scan: a lab, a site's score, participation." onClose={requestClose}
      footer={<Footer onClose={requestClose} onSave={save} saving={saving} label="Add" />}>
      {guard}
      <label className="block text-[11px] font-bold mb-2" style={{ color: 'var(--text-light)' }}>Name
        <input autoFocus value={title} onChange={(e) => setTitle(e.target.value.slice(0, 120))} placeholder="IXL 6.C.3"
          className={`${input} mt-1`} style={inputStyle} />
      </label>
      <div className="grid grid-cols-2 gap-2">
        <label className="block text-[11px] font-bold" style={{ color: 'var(--text-light)' }}>Kind of work
          <select value={category} onChange={(e) => setCategory(e.target.value)} className={`${input} mt-1`} style={inputStyle}>
            {CATEGORY_ORDER.map((c) => <option key={c} value={c}>{CATEGORY_LABELS[c]}</option>)}
          </select>
        </label>
        <label className="block text-[11px] font-bold" style={{ color: 'var(--text-light)' }}>Worth (points)
          <input inputMode="decimal" value={possible} onChange={(e) => setPossible(e.target.value)} className={`${input} mt-1`} style={inputStyle} />
        </label>
      </div>
      <label className="block text-[11px] font-bold mt-2" style={{ color: 'var(--text-light)' }}>Date
        <input type="date" value={day} onChange={(e) => e.target.value && setDay(e.target.value)} className={`${input} mt-1`} style={inputStyle} />
      </label>
      <p className="text-[12px] mt-2" style={{ color: 'var(--text-mid)' }}>For a site's percent score, make it worth 100 points.</p>
      <Problem text={error} />
    </Modal>
  );
}
