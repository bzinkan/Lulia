'use client';
import GoogleIcon from '@/components/GoogleIcon';
import WritingScores from '@/components/grades/WritingScores';
import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import {
  AlertTriangle, ArrowLeft, ArrowRight, Check, CheckCircle, ExternalLink, KeyRound, Loader2, Pencil, RotateCcw, UserPlus, X,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';
import SameAnswer from '@/components/grading/SameAnswer';
import { useClassContext, useItemClass } from '@/components/ClassContext';
import WhoseSelect, { LeaveOut } from '@/components/scan/WhoseSelect';
import {
  READ_NAME_LINE, SAY_WHOSE, addedLine, bareName, classroomName, nameToCheck, notOnListLine, rostersToLoad, whoseGroups,
} from '@/lib/whosePaper.mjs';
import { googleProductForUrl } from '@/lib/googleProducts.mjs';
import { allowedGoogleUrl } from '@/lib/integrationHandoff.mjs';
import { googleFileName } from '@/lib/gradebook.mjs';
import { markToSave, nextWaiting, reviewTotal } from '@/lib/reviewMarks.mjs';
import { forward, reviewKey, sheetDone } from '@/lib/reviewQueue.mjs';
import { CommentsBar, StudentComment } from '@/components/grades/StudentComment';

function errorText(err) {
  const text = String(err?.message || err || '');
  const match = text.match(/\{.*\}$/s);
  if (match) {
    try {
      const body = JSON.parse(match[0]);
      return body.error || body.detail || text;
    } catch { /* fall through */ }
  }
  return text;
}

const DECIDED = {
  rules: 'Checked by rule',
  model: 'Judged by AI',
  teacher: 'Your mark',
  none: 'Needs your mark',
};

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)', borderRadius: 14 };
const smallBtn = {
  border: '1px solid var(--border)', background: 'white', color: 'var(--text-mid)', borderRadius: 8,
  padding: '3px 8px', fontSize: 12, fontWeight: 700,
};
const field = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };

const OPEN_MARKS = /still needs? your mark/;

/** What a key fix did, in one line. */
function keyFixNote(r) {
  const parts = [`${r.rescored} waiting ${r.rescored === 1 ? 'paper' : 'papers'} marked again`];
  if (r.judged) parts.push(`${r.judged} of them by the AI judge`);
  if (r.kept_your_marks) parts.push(`${r.kept_your_marks} with your own mark left alone`);
  if (r.approved_waiting) parts.push(`${r.approved_waiting} approved (reopen to apply)`);
  const left = r.still_yours ? ` ${r.still_yours} still ${r.still_yours === 1 ? 'needs' : 'need'} your mark.` : '';
  return `Key fixed. ${parts.join(', ')}.${left}`;
}

/** How far through this sheet's papers for this class the teacher is. */
function Progress({ reviewed, papers }) {
  const share = Math.min(100, Math.round((reviewed / papers) * 100));
  return (
    <div className="flex items-center gap-2 mt-1.5" aria-label={`${reviewed} of ${papers} reviewed`}>
      <div className="h-1.5 w-28 rounded-full overflow-hidden" style={{ background: 'var(--border)' }}>
        <div className="h-full rounded-full" style={{ width: `${share}%`, background: 'var(--sage)' }} />
      </div>
      <span className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>{reviewed} of {papers} reviewed</span>
    </div>
  );
}

function StatePill({ state }) {
  const map = {
    needs_you: { label: 'Needs you', bg: 'var(--amber-bg)', color: 'var(--amber)' },
    ready: { label: 'Ready to approve', bg: 'rgba(78,140,150,0.12)', color: 'var(--teal)' },
    approved: { label: 'Approved', bg: 'var(--green-bg)', color: 'var(--green-text)' },
  };
  const cfg = map[state] || map.needs_you;
  return <span className="text-[12px] font-bold rounded-full px-2.5 py-1" style={{ background: cfg.bg, color: cfg.color }}>{cfg.label}</span>;
}

function Question({ grade, assignmentId, typed = false, commentsOn = false, onChanged, setError }) {
  const [editingRead, setEditingRead] = useState(false);
  const [read, setRead] = useState(grade.student_response || '');
  const [fixingKey, setFixingKey] = useState(false);
  const [keyText, setKeyText] = useState(grade.correct_answer || '');
  const [points, setPoints] = useState(String(Number(grade.points_earned ?? 0)));
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(null);
  const [offer, setOffer] = useState(false);
  const possible = Number(grade.points_possible || 1);

  useEffect(() => {
    setRead(grade.student_response || '');
    setKeyText(grade.correct_answer || '');
    setPoints(String(Number(grade.points_earned ?? 0)));
  }, [grade]);

  async function save(body) {
    setBusy(true); setError(null);
    try {
      await apiFetch(`/api/v1/grades/${grade.grade_id}`, { method: 'PATCH', body: JSON.stringify(body) });
      setEditingRead(false);
      await onChanged();
      setOffer(Object.hasOwn(body, 'points_earned'));
    } catch (e) {
      setError(errorText(e));
      setPoints(String(Number(grade.points_earned ?? 0)));
    }
    setBusy(false);
  }

  function savePoints(value, pressed = false) {
    const n = markToSave(value, grade, { pressed });
    if (n === null) { setPoints(String(Number(grade.points_earned ?? 0))); return; }
    setPoints(String(n));
    save({ points_earned: n });
  }

  async function fixKey() {
    setBusy(true); setError(null);
    try {
      const r = await apiFetch(`/api/v1/assignments/${assignmentId}/key-fix`, {
        method: 'POST',
        body: JSON.stringify({ question_number: grade.question_number, correct_answer: keyText.trim() }),
      });
      setFixingKey(false);
      setNote(keyFixNote(r));
      await onChanged();
    } catch (e) { setError(errorText(e)); }
    setBusy(false);
  }

  const flagged = grade.needs_review || (grade.decided_by === 'none' && !grade.teacher_override);
  const changed = grade.ai_points !== null && Number(grade.ai_points) !== Number(grade.points_earned);

  return (
    <article id={`q-${grade.question_number}`} className="p-3.5 scroll-mt-4" style={{ ...card, borderColor: flagged ? 'var(--mustard)' : 'var(--border)', borderWidth: flagged ? 1.5 : 1 }}>
      <div className="flex items-start gap-3">
        <div className="flex-1 min-w-0">
          <p className="text-[13.5px] font-semibold" style={{ color: 'var(--text-dark)' }}>
            {grade.question_number}. {grade.question_text || 'Question'}
          </p>
          <div className="grid grid-cols-[72px_1fr] gap-x-2 gap-y-1 mt-2 text-[13px]">
            <span style={{ color: 'var(--text-light)' }}>{typed ? 'Typed' : 'Lulia read'}</span>
            {editingRead ? (
              <span className="flex flex-wrap items-center gap-1.5">
                <input aria-label={`What the student wrote for question ${grade.question_number}`} value={read} onChange={(e) => setRead(e.target.value)} className="rounded-lg px-2 py-0.5 text-[13px] outline-none min-w-0" style={field} />
                <button type="button" disabled={busy} style={smallBtn} onClick={() => save({ student_response: read })}><Check className="w-3 h-3 inline" /> Mark again</button>
                <button type="button" aria-label="Cancel" style={smallBtn} onClick={() => { setEditingRead(false); setRead(grade.student_response || ''); }}><X className="w-3 h-3" /></button>
              </span>
            ) : (
              <span className="flex items-center gap-1.5 min-w-0">
                <b className="break-words" style={{ color: 'var(--text-dark)' }}>{grade.student_response || <em className="font-normal" style={{ color: 'var(--text-light)' }}>nothing</em>}</b>
                <button type="button" aria-label={`Correct what Lulia read for question ${grade.question_number}`} title="Lulia misread this" onClick={() => setEditingRead(true)} style={{ color: 'var(--text-light)' }}><Pencil className="w-3 h-3" /></button>
              </span>
            )}
            {grade.work?.length > 0 && (
              <>
                <span style={{ color: 'var(--text-light)' }}>Steps</span>
                <ol className="list-decimal ml-4 break-words" style={{ color: 'var(--text-mid)' }}>
                  {grade.work.map((line, i) => <li key={i}>{line}</li>)}
                </ol>
              </>
            )}
            <span style={{ color: 'var(--text-light)' }}>Key</span>
            {fixingKey ? (
              <span className="flex flex-wrap items-center gap-1.5">
                <input aria-label={`Right answer for question ${grade.question_number}`} value={keyText} onChange={(e) => setKeyText(e.target.value)} className="rounded-lg px-2 py-0.5 text-[13px] outline-none min-w-0" style={field} />
                <button type="button" disabled={busy || !keyText.trim()} style={smallBtn} onClick={fixKey}>Fix for this sheet</button>
                <button type="button" aria-label="Cancel" style={smallBtn} onClick={() => { setFixingKey(false); setKeyText(grade.correct_answer || ''); }}><X className="w-3 h-3" /></button>
              </span>
            ) : (
              <span className="flex items-center gap-1.5 min-w-0">
                <span className="break-words" style={{ color: 'var(--text-dark)' }}>{grade.correct_answer || '—'}</span>
                <button type="button" aria-label={`The key is wrong for question ${grade.question_number}`} title="The key is wrong" onClick={() => setFixingKey(true)} style={{ color: 'var(--text-light)' }}><KeyRound className="w-3 h-3" /></button>
              </span>
            )}
          </div>
        </div>
        {!grade.analytic_rubric && <div className="shrink-0 text-right">
          <div className="flex items-center justify-end gap-1">
            <input
              aria-label={`Points for question ${grade.question_number}`} type="number" min="0" max={possible} step="0.5" value={points} disabled={busy}
              onChange={(e) => setPoints(e.target.value)} onBlur={(e) => savePoints(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }}
              className="w-14 rounded-lg px-1.5 py-1 text-[14px] font-bold text-center outline-none" style={field}
            />
            <span className="text-[13px]" style={{ color: 'var(--text-mid)' }}>/ {possible}</span>
          </div>
          <div className="flex justify-end gap-1 mt-1.5">
            <button type="button" disabled={busy} style={smallBtn} onClick={() => savePoints('0', true)}>None</button>
            <button type="button" disabled={busy} style={smallBtn} onClick={() => savePoints(String(possible), true)}>Full</button>
            {!grade.teacher_override && grade.same?.papers.length > 0 && grade.points_earned > 0
              && grade.points_earned < possible && (
              <button type="button" disabled={busy} style={smallBtn}
                onClick={() => savePoints(String(grade.points_earned), true)}>Keep {Number(grade.points_earned)}</button>
            )}
          </div>
        </div>}
      </div>
      {grade.analytic_rubric && <WritingScores grade={grade} busy={busy} onSave={save} />}
      {grade.reason && (
        <p className="text-[12.5px] mt-2 pt-2 flex items-start gap-1.5" style={{ color: 'var(--text-mid)', borderTop: '1px dashed var(--border)' }}>
          {flagged && <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" style={{ color: 'var(--amber)' }} />}
          <span>
            <b style={{ color: 'var(--text-light)' }}>{DECIDED[grade.decided_by] || 'Why'}:</b> {grade.reason}
            {changed && <span style={{ color: 'var(--text-light)' }}> Lulia first gave {Number(grade.ai_points)}.</span>}
          </span>
        </p>
      )}
      <SameAnswer grade={grade} offer={offer} dismiss={() => setOffer(false)} disabled={busy} onChanged={onChanged} />
      {note && <p className="text-[12px] mt-1.5 font-semibold" style={{ color: 'var(--green-text)' }}>{note}</p>}
      {commentsOn && <StudentComment grade={grade} onError={(m) => setError(errorText(m))} />}
    </article>
  );
}

/** The score that counts in the gradebook for this paper (Phase 149): Lulia's marks, a score the teacher typed instead,
 *  a missing mark or an excuse. Typing a score leaves the paper and its marks as they are. */
function GradebookScore({ paper, onChanged }) {
  const book = paper.gradebook;
  const [open, setOpen] = useState(false);
  const [points, setPoints] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  if (!book) return null;                 // a paper with no student or class has no gradebook cell
  const outOf = book.possible ?? paper.possible;
  const link = 'inline-flex items-center gap-1 text-[12px] font-bold underline disabled:opacity-50';

  async function save(status, value) {
    setBusy(true); setError(null);
    try {
      await apiFetch(`/api/v1/gradebook/classes/${book.class_id}/marks`, {
        method: 'PUT', body: JSON.stringify({ column: book.column, student_id: book.student_id, status, points: value ?? null }),
      });
      setOpen(false); setPoints('');
      await onChanged();
    } catch (e) {
      setError(errorText(e));
    }
    setBusy(false);
  }

  function submit(e) {
    e.preventDefault();
    const value = Number(points);
    if (points.trim() === '' || !Number.isFinite(value) || value < 0) { setError('Type the points, for example 15.'); return; }
    save('score', value);
  }

  const said = book.status === 'missing' ? 'Gradebook: marked missing'
      : book.status === 'excused' ? 'Gradebook: excused' : null;
  return (
    <div className="mt-1 text-[12px]" style={{ color: 'var(--text-mid)' }}>
      {said && <div>{said}</div>}
      {open ? (
        <form onSubmit={submit} className="flex items-center justify-end gap-1.5 mt-1">
          <input autoFocus inputMode="decimal" value={points} onChange={(e) => setPoints(e.target.value)} aria-label="Score for the gradebook"
            placeholder="Points" className="w-16 rounded-lg px-2 py-1 text-[13px] text-right outline-none" style={field} />
          <span className="font-bold">/ {outOf}</span>
          <button type="submit" disabled={busy} className="action-primary rounded-lg px-2.5 py-1 text-[12px] font-bold">
            {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : 'Save'}
          </button>
          <button type="button" onClick={() => { setOpen(false); setError(null); }} aria-label="Cancel" className="p-1" style={{ color: 'var(--text-light)' }}>
            <X className="w-3.5 h-3.5" />
          </button>
        </form>
      ) : (
        <div className="flex justify-end gap-3 mt-0.5">
          {book.status !== 'excused' && (
            <button type="button" disabled={busy} onClick={() => { setOpen(true); setPoints(book.status === 'score' ? String(Number(book.points)) : ''); }}
              className={link} style={{ color: 'var(--teal)' }}>
              <Pencil className="w-3 h-3" /> {book.status === 'score' ? 'Change it' : 'Give a different score'}
            </button>
          )}
          {(book.status === 'score' || book.status === 'missing') && (
            <button type="button" disabled={busy} onClick={() => save('clear')} className={link} style={{ color: 'var(--teal)' }}>
              {busy ? <Loader2 className="w-3 h-3 animate-spin" /> : null} Use these marks
            </button>
          )}
        </div>
      )}
      {error && <p className="mt-1" style={{ color: 'var(--red)' }}>{error}</p>}
    </div>
  );
}

/** One paper: the scan beside each question, what Lulia read, the key, the mark and why. */
export default function ReviewPaper() {
  const { id } = useParams();
  const router = useRouter();
  const [paper, setPaper] = useState(null);
  const [rosters, setRosters] = useState({});
  const [changing, setChanging] = useState(false);     // naming again a paper with no code (Phase 188)
  const { classes } = useClassContext();
  const [error, setError] = useState(null);
  const [added, setAdded] = useState(null);            // the Classroom name just put on the class list (2026-12-09)
  const [busy, setBusy] = useState(null);
  // A link from a class summary names a question; its anchor exists only after the paper has loaded.
  useEffect(() => {
    if (paper?.submission_id !== id) return;
    const anchor = window.location.hash.slice(1);
    if (/^q-\d+$/.test(anchor)) document.getElementById(anchor)?.scrollIntoView({ block: 'start' });
  }, [id, paper?.submission_id]);
  useItemClass(paper?.effective_class_id || paper?.class_id);          // a paper is reviewed in its own class
  const onPage = useRef(true);
  useEffect(() => { onPage.current = true; return () => { onPage.current = false; }; }, []);

  const load = useCallback(async () => {
    const d = await apiFetch(`/api/v1/submissions/${id}/review`);
    setPaper(d);
    return d;
  }, [id]);

  useEffect(() => {
    setPaper(null);
    setAdded(null);
    load().catch((e) => setError(errorText(e)));
  }, [load]);

  const needsStudent = paper && !paper.student_id && paper.class_id;
  // A paper with no code can be renamed until it is approved, and may be any of the teacher's classes' (Phase 188).
  const canRename = paper && paper.plain && paper.student_id && !paper.approved_at;
  const naming = needsStudent || (canRename && changing);
  const rosterKey = naming ? rostersToLoad([{ ...paper, student_id: null }], classes).join(',') : '';
  useEffect(() => {
    rosterKey.split(',').filter(Boolean).forEach((cid) => {
      apiFetch(`/api/v1/classes/${cid}/students`).then((d) => setRosters((r) => ({ ...r, [cid]: d.students || [] })))
        .catch(() => setRosters((r) => ({ ...r, [cid]: [] })));
    });
  }, [rosterKey]);
  const whoseLists = naming
    ? whoseGroups({ classes, rosters, ownClassId: paper.class_id, ownClassName: paper.class_name, plain: paper.plain, taken: [...(paper.taken || []), ...(paper.student_id ? [paper.student_id] : [])] })
    : [];

  async function act(name, path, then) {
    setBusy(name); setError(null);
    try {
      await apiFetch(path, { method: 'POST' });
      if (!onPage.current) return;        // the teacher went to another class meanwhile
      if (then) await then(); else await load();
    } catch (e) {
      setError(errorText(e));
      await load().catch(() => {});
    }
    setBusy(null);
  }

  async function whose(studentId) {
    if (!studentId) return;
    setError(null);
    try {
      await apiFetch(`/api/v1/submissions/${id}/student`, { method: 'PUT', body: JSON.stringify({ student_id: studentId }) });
      setChanging(false);
      await load();
    } catch (e) { setError(errorText(e)); }
  }

  // A Classroom paper whose student is not on the class list: put the name Classroom gave on it (2026-12-09).
  async function addToList() {
    setBusy('add'); setError(null);
    try {
      const r = await apiFetch(`/api/v1/submissions/${id}/add-student`, { method: 'POST' });
      if (!onPage.current) return;
      setAdded(addedLine(r, paper.class_name));
      setRosters({});                      // the list changed: read it again when it is next needed
      await load();
    } catch (e) {
      setError(errorText(e));
      await load().catch(() => {});
    }
    setBusy(null);
  }

  async function leaveOut() {
    setBusy('leave'); setError(null);
    try {
      await apiFetch(`/api/v1/submissions/${id}/leave-out`, { method: 'POST' });
      if (!onPage.current) return;
      const go = forward(paper);
      router.push(go ? go.href : '/grades?view=review');
    } catch (e) {
      setError(errorText(e));
      setBusy(null);
    }
  }

  // After Approve and next: the next paper of the sheet, or, on the last one, this page again, which then says
  // the sheet is done and offers the next sheet (Phase 191). It used to drop the teacher back on the list.
  function goOn(p) {
    return p.next_id ? router.push(`/grades/${p.next_id}`) : load();
  }

  // A approves and goes on, the right arrow skips (Phase 191). Never while typing in a box (reviewKey).
  useEffect(() => {
    if (!paper) return undefined;
    function onKey(e) {
      const key = reviewKey(e);
      if (!key || busy) return;
      if (key === 'approve') {
        if (paper.review_state === 'approved' || (paper.blockers || []).length > 0) return;
        e.preventDefault();
        act('approve-next', `/api/v1/submissions/${id}/approve`, () => goOn(paper));
        return;
      }
      const go = forward(paper);
      if (!go) return;
      e.preventDefault();
      router.push(go.href);
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [paper, busy]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!paper) {
    return (
      <div className="max-w-[1200px] mx-auto py-16 flex items-center justify-center gap-2 text-[14px]" style={{ color: error ? 'var(--red)' : 'var(--text-mid)' }}>
        {error || <><Loader2 className="w-5 h-5 animate-spin" /> Opening the paper…</>}
      </div>
    );
  }

  const approved = paper.review_state === 'approved';
  const blocked = (paper.blockers || []).length > 0;
  const fromClassroom = classroomName(paper);     // a Classroom name not on the class list (2026-12-09)
  const fromForm = paper.classroom?.kind === 'form';
  const total = reviewTotal(paper);
  const overridden = paper.gradebook?.status === 'score';
  const next = () => goOn(paper);
  const onward = nextWaiting(paper);     // an approved paper still leads to the next one waiting
  const skip = approved ? null : forward(paper);     // a paper the teacher wants to come back to
  const done = sheetDone(paper);

  return (
    <div className="max-w-[1200px] mx-auto">
      <Link href="/grades?view=review" className="inline-flex items-center gap-1 text-[13px] mb-3" style={{ color: 'var(--text-mid)' }}>
        <ArrowLeft className="w-4 h-4" /> Grades
      </Link>

      <header className="flex flex-wrap items-center gap-3 mb-4">
        <div className="flex-1 min-w-[220px]">
          <h1 className="font-serif text-[26px] leading-tight" style={{ color: 'var(--text-dark)' }}>{paper.student_name || 'Unknown student'}</h1>
          <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>{paper.class_name ? `${paper.class_name} · ` : ''}{paper.assignment_title}</p>
          {nameToCheck(paper) && paper.name_picture && (
            <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <a href={paper.name_picture} target="_blank" rel="noreferrer" title="Open the picture full size">
                <img crossOrigin="use-credentials" src={paper.name_picture} alt="Where the name is written on this paper" className="h-12 max-w-[260px] rounded-lg object-contain object-left bg-white" style={{ border: '1px solid var(--border)' }} />
              </a>
              <span>{READ_NAME_LINE}</span>
            </div>
          )}
          {canRename && !changing && (
            <button type="button" onClick={() => setChanging(true)} className="mt-1 text-[12.5px] font-bold" style={{ color: 'var(--coral)' }}>
              Not {bareName(paper.student_name)}? Change
            </button>
          )}
          {canRename && changing && (
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <WhoseSelect groups={whoseLists} onPick={whose} label="Whose paper is it?" className="rounded-lg px-2 py-1 text-[12.5px] outline-none" style={field} />
              <button type="button" onClick={() => setChanging(false)} className="text-[12.5px] font-bold" style={{ color: 'var(--text-mid)' }}>Keep {bareName(paper.student_name)}</button>
            </div>
          )}
          {allowedGoogleUrl(paper.classroom?.url) && (
            <a href={allowedGoogleUrl(paper.classroom.url)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 mt-1 text-[13px] font-bold underline" style={{ color: 'var(--teal)' }}>
              <GoogleIcon product={googleProductForUrl(paper.classroom.url)} size={16} />
              Open their {fromForm ? 'response' : googleFileName(paper.classroom.url)} in Google <ExternalLink className="w-3.5 h-3.5" aria-hidden />
            </a>
          )}
          {paper.progress?.papers > 0 && <Progress {...paper.progress} />}
          {!approved && (
            <p className="mt-1 text-[11.5px]" style={{ color: 'var(--text-light)' }}>
              Keys: <kbd className="font-bold">A</kbd> approves and goes on{skip ? <>, <kbd className="font-bold">→</kbd> skips</> : ''}.
            </p>
          )}
        </div>
        <div className="text-right">
          <div className="text-[22px] font-bold leading-none" style={{ color: 'var(--text-dark)' }}>{total.percentage == null ? '–' : `${total.percentage}%`}</div>
          <div className="text-[12px]" style={{ color: 'var(--text-light)' }}>
            {total.earned} of {total.possible} points{overridden && ' · Gradebook score'}
          </div>
          {overridden && <div className="mt-1 text-[12px]" style={{ color: 'var(--text-mid)' }}>Paper marks · {paper.earned} of {paper.possible}</div>}
          <GradebookScore key={paper.submission_id} paper={paper} onChanged={load} />
        </div>
        <StatePill state={paper.review_state} />
        {approved ? (
          <>
            <button type="button" disabled={!!busy} onClick={() => act('reopen', `/api/v1/submissions/${id}/reopen`)} className="flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-[13px] font-bold" style={{ border: '1px solid var(--border)', color: 'var(--text-mid)', background: 'white' }}>
              {busy === 'reopen' ? <Loader2 className="w-4 h-4 animate-spin" /> : <RotateCcw className="w-4 h-4" />} Reopen
            </button>
            {onward && (
              <Link href={onward.href} className="action-primary flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-[13px] font-extrabold">
                Next paper <span className="font-semibold" style={{ opacity: 0.85 }}>· {onward.left} waiting</span>
                <ArrowRight className="w-4 h-4" aria-hidden />
              </Link>
            )}
          </>
        ) : (
          <>
            {skip && (
              <Link href={skip.href} className="flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-[13px] font-bold" style={{ border: '1px solid var(--border)', color: 'var(--text-mid)', background: 'white' }}>
                {skip.sheet ? 'Skip to the next sheet' : 'Skip for now'} <ArrowRight className="w-4 h-4" aria-hidden />
              </Link>
            )}
            <button type="button" disabled={!!busy || blocked} onClick={() => act('approve', `/api/v1/submissions/${id}/approve`)} className="rounded-xl px-3.5 py-2 text-[13px] font-bold disabled:opacity-50" style={{ border: '1px solid var(--border)', color: 'var(--text-mid)', background: 'white' }}>
              Approve
            </button>
            <button type="button" disabled={!!busy || blocked} onClick={() => act('approve-next', `/api/v1/submissions/${id}/approve`, next)} className="action-primary flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-[13px] font-extrabold">
              {busy === 'approve-next' ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />}
              {paper.next_id ? 'Approve and next' : 'Approve and finish'}
            </button>
          </>
        )}
      </header>

      {done && (
        <div role="status" className="mb-3 flex flex-wrap items-center gap-3 rounded-xl px-4 py-3" style={{ background: 'var(--green-bg)', border: '1px solid var(--border)' }}>
          <CheckCircle className="w-5 h-5 shrink-0" style={{ color: 'var(--green-text)' }} aria-hidden />
          <p className="flex-1 min-w-[220px] text-[13.5px]" style={{ color: 'var(--text-dark)' }}>
            <b>Every paper of {paper.assignment_title} is approved{paper.class_name ? ` for ${paper.class_name}` : ''}.</b>
            {paper.next_sheet ? ' Another sheet is waiting.' : ' Nothing else is waiting in this class.'}
          </p>
          {paper.next_sheet ? (
            <Link href={`/grades/${paper.next_sheet.first_id}`} className="action-primary flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-[13px] font-extrabold">
              Next sheet: {paper.next_sheet.title}
              <span className="font-semibold" style={{ opacity: 0.85 }}>· {paper.next_sheet.waiting} waiting</span>
              <ArrowRight className="w-4 h-4" aria-hidden />
            </Link>
          ) : (
            <Link href="/grades?view=review" className="flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-[13px] font-bold" style={{ border: '1px solid var(--border)', color: 'var(--text-mid)', background: 'white' }}>
              Back to Review
            </Link>
          )}
        </div>
      )}

      {error && <p className="text-[13px] mb-3 rounded-lg px-3 py-2" style={{ background: 'var(--amber-bg)', color: 'var(--red)' }}>{error}</p>}
      {added && !fromClassroom && (
        <p role="status" className="text-[13px] mb-3 rounded-lg px-3 py-2 font-semibold" style={{ background: 'var(--green-bg)', color: 'var(--green-text)' }}>{added}</p>
      )}
      {blocked && (
        <div className="mb-3 rounded-xl px-3.5 py-2.5 text-[13px]" style={{ background: 'var(--amber-bg)', color: 'var(--text-dark)' }}>
          <b>Before this can count:</b> {paper.blockers.filter((b) => !OPEN_MARKS.test(b) && !(fromClassroom && b === SAY_WHOSE)).join(' ')}
          {fromClassroom && (
            <>
              {' '}{notOnListLine(fromClassroom, paper.class_name)}
              <button type="button" disabled={!!busy} onClick={addToList}
                className="action-primary ml-2 inline-flex items-center gap-1.5 rounded-lg px-3 py-1 text-[12.5px] font-bold align-middle">
                {busy === 'add' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <UserPlus className="w-3.5 h-3.5" aria-hidden />}
                Add {fromClassroom} to the class list
              </button>
              <WhoseSelect groups={whoseLists} onPick={whose} disabled={!!busy} label="Or choose who it is"
                className="ml-2 rounded-lg px-2 py-1 text-[12.5px] outline-none align-middle" style={field} />
            </>
          )}
          {(paper.open_questions || []).length > 0 && (
            <span>
              {' '}{(paper.open_questions.length === 1 ? 'Question' : 'Questions')}{' '}
              {paper.open_questions.map((n, i) => (
                <span key={n}>
                  {i > 0 && (i === paper.open_questions.length - 1 ? ' and ' : ', ')}
                  <a href={`#q-${n}`} className="font-bold underline" style={{ color: 'var(--coral)' }}
                    onClick={(e) => { e.preventDefault(); document.getElementById(`q-${n}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }}>{n}</a>
                </span>
              ))}
              {paper.open_questions.length === 1 ? ' still needs' : ' still need'} your mark.
            </span>
          )}
          {needsStudent && paper.name_picture && (
            <img crossOrigin="use-credentials" src={paper.name_picture} alt="Where the name is written on this paper" className="ml-2 inline-block align-middle h-14 max-w-[280px] rounded-lg object-contain object-left bg-white" style={{ border: '1px solid var(--border)' }} />
          )}
          {needsStudent && !fromClassroom && (
            <WhoseSelect groups={whoseLists} onPick={whose} className="ml-2 rounded-lg px-2 py-1 text-[12.5px] outline-none" style={field} />
          )}
          {needsStudent && paper.plain && <span className="ml-2"><LeaveOut className="text-[12.5px]" busy={!!busy} onLeave={leaveOut} /></span>}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
        <section aria-label={fromForm ? 'The Google Forms response' : paper.classroom ? 'The turned-in slides' : 'The scanned paper'} className="space-y-3 lg:sticky lg:top-4 lg:max-h-[calc(100vh-40px)] lg:overflow-y-auto rounded-xl">
          {paper.classroom && (
            <div className="p-5 text-[13.5px]" style={{ ...card, color: 'var(--text-mid)' }}>
              <p className="flex items-center gap-1.5 font-bold mb-1" style={{ color: 'var(--text-dark)' }}>
                <GoogleIcon product={fromForm ? 'forms' : 'classroom'} /> {fromForm ? 'Google Forms quiz from Google Classroom' : 'Student slides from Google Classroom'}
              </p>
              <p>{fromForm ? 'Lulia read this student’s response to the Form and marked it with the key in Lulia. The response stays in Google Forms.'
                : 'Lulia read what was typed in the answer boxes. The student’s copy stays in Google and may have changed since.'}</p>
              {paper.classroom.note && (
                <p className="mt-2 flex items-start gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" style={{ color: 'var(--amber)' }} aria-hidden /> {paper.classroom.note}
                </p>
              )}
              {allowedGoogleUrl(paper.classroom.url) && (
                <a href={allowedGoogleUrl(paper.classroom.url)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 mt-3 rounded-xl px-3.5 py-2 text-[13px] font-bold" style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--coral)' }}>
                  <GoogleIcon product={googleProductForUrl(paper.classroom.url)} />
                  Open their {fromForm ? 'response' : googleFileName(paper.classroom.url)} <ExternalLink className="w-3.5 h-3.5" aria-hidden />
                </a>
              )}
            </div>
          )}
          {!paper.classroom && (paper.pages || []).length === 0 && (
            <div className="p-8 text-center text-[13px]" style={{ ...card, color: 'var(--text-light)' }}>No scanned page for this paper.</div>
          )}
          {(paper.pages || []).map((p) => (
            // eslint-disable-next-line @next/next/no-img-element
            <img crossOrigin="use-credentials" key={p.page} src={p.url} alt={`Scanned page ${p.page}, with the name removed`} className="w-full rounded-xl bg-white" style={{ border: '1px solid var(--border)' }} />
          ))}
        </section>
        <section aria-label="Questions and marks" className="space-y-2.5">
          <CommentsBar comments={paper.comments} submissionId={id} papers={paper.progress?.papers || 1} onDrafted={load} onError={(m) => setError(errorText(m))} />
          {(paper.grades || []).map((g) => (
            <Question key={g.grade_id} grade={g} assignmentId={paper.assignment_id} typed={Boolean(paper.classroom)} commentsOn={Boolean(paper.comments?.on)} onChanged={load} setError={setError} />
          ))}
        </section>
      </div>
    </div>
  );
}
