'use client';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import {
  AlertTriangle, CheckCircle, Loader2, Printer, ScanLine, Upload, Users,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { printedAny } from '@/lib/printShelf.mjs';
import { useClassContext } from '@/components/ClassContext';
import StackTray from '@/components/scan/StackTray';
import WhoseSelect, { LeaveOut } from '@/components/scan/WhoseSelect';
import { READ_NAME_LINE, leftOutLine, nameToCheck, noteBesideName, papersRead, rostersToLoad, takenFor, unnamedLine, whoseGroups } from '@/lib/whosePaper.mjs';

// Lulia Scan stage 1: scan a stack of sheets printed with a scan code on any
// scanner or copier (or photograph the pages), and the stack grades itself.
// The code says which sheet, class and student each page is, so nothing is typed
// and the class open in the app has no say in where a paper lands.
// Printing is not done here (Phase 153): it happens days before, where a sheet is
// planned (the class folder's Materials, the Calendar, the sheet's own page).

const card = {
  background: 'var(--warm-card)',
  border: '1px solid var(--border)',
  borderRadius: 16,
  boxShadow: '0 4px 16px var(--shadow)',
};
const heading = { fontFamily: "'DM Serif Display', serif", color: 'var(--text-dark)' };
const actionLayout = 'inline-flex items-center justify-center gap-1.5 rounded-xl px-3.5 py-[9px] text-[13px] font-bold';
const primaryAction = `action-primary ${actionLayout}`;

function message(err) {
  return plainError(err, "Lulia couldn't do that. Try again in a moment.");
}

/**
 * Where printing is, in a line. A scan is read by the code Lulia prints on each page, so a class with nothing
 * printed yet is told that before it scans. Whether anything is printed is unknown until the list loads, and a
 * list that did not load stays unknown: only a list that loaded with nothing printed says "nothing".
 */
function PrintFirst({ classId, className }) {
  const [printed, setPrinted] = useState(null);
  useEffect(() => {
    setPrinted(null);
    if (!classId) return undefined;
    let live = true;
    apiFetch(`/api/v1/class-folders/${encodeURIComponent(classId)}/printable`)
      .then((d) => { if (live) setPrinted(printedAny(d.lessons)); })
      .catch(() => {});
    return () => { live = false; };
  }, [classId]);

  const folder = classId ? `/classes/${classId}` : '/classes';
  const sheets = classId ? `${folder}?tab=materials` : folder;
  const link = { color: 'var(--coral)' };

  if (printed === false) {
    return (
      <div style={card} className="p-4 flex flex-wrap items-center gap-x-4 gap-y-3" role="note">
        <Printer className="w-5 h-5 shrink-0" style={{ color: 'var(--coral)' }} aria-hidden="true" />
        <div className="flex-1 min-w-[240px]">
          <p className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>Nothing is printed for {className || 'this class'} yet.</p>
          <p className="text-sm" style={{ color: 'var(--text-mid)' }}>
            Print sheets from Lulia when you can: the small code on each page tells Lulia the sheet, the class and whose paper it is. A worksheet of your own gets the code too. Copies printed without it can still be scanned, and you say which sheet they are and whose each paper is.
          </p>
        </div>
        <Link href={sheets} className={primaryAction}><Printer className="w-4 h-4" /> Print sheets</Link>
      </div>
    );
  }
  return (
    <p className="text-sm flex flex-wrap items-center gap-x-2 gap-y-1" style={{ color: 'var(--text-mid)' }}>
      <Printer className="w-4 h-4 shrink-0" style={{ color: 'var(--teal)' }} aria-hidden="true" />
      Papers printed from Lulia carry a code, so Lulia knows whose each one is. Copies without it can be graded too.
      <Link href={sheets} className="font-bold" style={link}>Print sheets &rsaquo;</Link>
      {classId && (
        <>
          <span aria-hidden="true" style={{ color: 'var(--text-light)' }}>·</span>
          <Link href={`${folder}?tab=students`} className="font-bold inline-flex items-center gap-1" style={link}>
            <Users className="w-4 h-4" aria-hidden="true" /> Class list &rsaquo;
          </Link>
        </>
      )}
    </p>
  );
}

function HeldStack({ held, classes, onResolve, busy }) {
  const [classId, setClassId] = useState(held.suggested_class_id || '');
  return (
    <div className="rounded-xl p-3" style={{ background: 'var(--amber-bg)' }}>
      <p className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>
        {held.copies} {held.copies === 1 ? 'paper' : 'papers'} of &ldquo;{held.title}&rdquo; {held.copies === 1 ? 'has' : 'have'} no class on {held.copies === 1 ? 'it' : 'them'}. Which class?
      </p>
      <p className="text-xs mb-2" style={{ color: 'var(--text-mid)' }}>These were printed before sheets carried their class. Nothing is graded until you choose.</p>
      <div className="flex flex-wrap gap-2">
        <select
          aria-label={`Class for ${held.title}`} value={classId} onChange={(e) => setClassId(e.target.value)}
          className="rounded-xl px-2 py-1.5 text-sm outline-none" style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
        >
          <option value="">Choose a class</option>
          {classes.map((c) => <option key={c.class_id} value={c.class_id}>{c.name}</option>)}
        </select>
        <button className={primaryAction} disabled={!classId || busy} onClick={() => onResolve(held.code, classId)}>
          Grade them
        </button>
      </div>
    </div>
  );
}

const STATE_PILL = {
  needs_you: ['Needs you', { background: 'var(--amber-bg)', color: 'var(--amber)' }],
  ready: ['Ready to approve', { background: 'rgba(78,140,150,0.12)', color: 'var(--teal)' }],
  approved: ['Approved', { background: 'var(--green-bg)', color: 'var(--green-text)' }],
};

function Results({ batch, classes, onAssigned, onResolve, busy }) {
  const s = batch.summary || {};
  const copies = batch.copies || [];
  const review = copies.filter((c) => c.review_state === 'needs_you');
  const clean = copies.filter((c) => c.review_state === 'ready');
  const [approving, setApproving] = useState(false);
  const held = batch.held || [];
  const inStack = batch.classes || [];
  // Papers with no code and no name (Phase 181): until they are named nobody can say who is missing.
  const unnamed = inStack.reduce((n, c) => n + (c.unnamed || 0), 0);
  const [saving, setSaving] = useState(null);
  const [rosters, setRosters] = useState({});
  const [problem, setProblem] = useState(null);     // a name that did not save says so, under the papers (Phase 141)
  const [approveProblem, setApproveProblem] = useState(null);   // and an approve that failed, under its button at the top

  // "Whose paper is this?" lists that paper's own class, and every class of the teacher's for a paper with no code:
  // one stack can hold two classes, and a paper goes to its student's class (Phase 188).
  const classKey = useMemo(() => rostersToLoad(copies, classes).join(','), [copies, classes]);
  useEffect(() => {
    classKey.split(',').filter(Boolean).forEach((id) => {
      apiFetch(`/api/v1/classes/${id}/students`).then((d) => setRosters((r) => ({ ...r, [id]: d.students }))).catch(() => {});
    });
  }, [classKey]);

  async function approveClean() {
    setApproving(true); setApproveProblem(null);
    try {
      await apiFetch(`/api/v1/scan-batches/${batch.batch_id}/approve-clean`, { method: 'POST' });
      onAssigned();
    } catch (e) {
      setApproveProblem(plainError(e, "Lulia couldn't approve those papers. They are as they were. Try again in a moment."));
    }
    setApproving(false);
  }

  async function assign(submissionId, studentId) {
    if (!studentId) return;
    setSaving(submissionId); setProblem(null);
    try {
      await apiFetch(`/api/v1/submissions/${submissionId}/student`, { method: 'PUT', body: JSON.stringify({ student_id: studentId }) });
      onAssigned();
    } catch (e) {
      setProblem(plainError(e, "Lulia couldn't save whose paper that is. Choose the student again in a moment."));
    }
    setSaving(null);
  }

  async function leaveOut(submissionId) {
    setSaving(submissionId); setProblem(null);
    try {
      await apiFetch(`/api/v1/submissions/${submissionId}/leave-out`, { method: 'POST' });
      onAssigned();
    } catch (e) {
      setProblem(plainError(e, "Lulia couldn't leave that paper out. It is as it was. Try again in a moment."));
    }
    setSaving(null);
  }

  if (batch.status === 'failed') {
    return <p role="alert" className="text-sm" style={{ color: 'var(--red)' }}>Nothing in this stack was graded. {s.error || 'Lulia could not read this stack. Try it again.'}</p>;
  }
  return (
    <div className="space-y-4">
      {/* The counts, and beside them what to do next: a long stack is not scrolled past to reach Approve and Review. */}
      <div className="flex flex-wrap items-center gap-3">
        {[
          [papersRead(copies, batch.roster_size, unnamed), 'papers read', 'var(--sage)'],
          [String(review.length), 'need you', review.length ? 'var(--mustard)' : 'var(--sage)'],
          [unnamed ? '–' : String((batch.missing || []).length), 'not in the stack', (batch.missing || []).length ? 'var(--coral)' : 'var(--sage)'],
          [String((batch.problems || []).length), 'pages not matched', (batch.problems || []).length ? 'var(--coral)' : 'var(--sage)'],
        ].map(([n, label, color]) => (
          <div key={label} className="rounded-xl px-4 py-3" style={{ border: '1px solid var(--border)', background: 'white', minWidth: 116 }}>
            <div className="text-[22px] font-bold" style={{ color }}>{n}</div>
            <div className="text-xs" style={{ color: 'var(--text-mid)' }}>{label}</div>
          </div>
        ))}
        {/* Beside the counts while both buttons fit on a line there; on a narrower page, on a line of their own under them. */}
        <div className="flex-1 min-w-[min(100%,500px)] flex flex-wrap items-center justify-end gap-x-3 gap-y-2">
          {clean.length > 0 && (
            <button className={review.length ? `action-secondary ${actionLayout}` : primaryAction} disabled={approving} onClick={approveClean}>
              {approving ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />} Approve the {clean.length} with nothing flagged
            </button>
          )}
          {review.length > 0 && (
            <Link href={`/grades/${review[0].submission_id}`} className={primaryAction}>Review the {review.length} that need you</Link>
          )}
          <Link href="/grades?view=review" className="text-sm font-bold" style={{ color: 'var(--coral)' }}>Open Grades &rsaquo;</Link>
        </div>
      </div>
      {approveProblem && <p role="alert" className="text-sm font-semibold" style={{ color: 'var(--red)' }}>{approveProblem}</p>}

      {held.map((h) => <HeldStack key={h.code} held={h} classes={classes} onResolve={onResolve} busy={busy} />)}

      {inStack.length > 0 && (
        <div className="space-y-1">
          {inStack.map((c) => (
            <p key={c.class_id} className="text-sm" style={{ color: 'var(--text-mid)' }}>
              <b style={{ color: 'var(--text-dark)' }}>{c.name || 'A class'}:</b> {c.copies} {c.copies === 1 ? 'paper' : 'papers'} filed
              {c.unnamed > 0
                ? unnamedLine(c.unnamed, classes.length)
                : unnamed > 0 ? '.' : c.missing.length > 0 ? `. Not in the stack: ${c.missing.map((m) => m.label).join(', ')}` : c.roster_size ? '. Everyone is in.' : ''}
            </p>
          ))}
        </div>
      )}

      {leftOutLine(batch.left_out) && (
        <p className="text-sm" style={{ color: 'var(--text-mid)' }}>{leftOutLine(batch.left_out)}</p>
      )}
      {s.replaced > 0 && (
        <p className="text-sm" style={{ color: 'var(--text-mid)' }}>
          {s.replaced === 1 ? '1 paper was' : `${s.replaced} papers were`} scanned before. The new scan took the place of the earlier one.
        </p>
      )}
      {s.duplicate_files > 0 && (
        <p className="text-sm" style={{ color: 'var(--text-mid)' }}>
          {s.duplicate_files === 1 ? '1 file was' : `${s.duplicate_files} files were`} sent twice and read once.
        </p>
      )}
      {batch.rescanned_later > 0 && (
        <p className="text-sm" style={{ color: 'var(--text-mid)' }}>
          {batch.rescanned_later === 1 ? '1 paper from this stack was' : `${batch.rescanned_later} papers from this stack were`} scanned again later. The later scan holds the grade.
        </p>
      )}
      {(batch.problem_groups || []).length > 0 && (
        <div className="rounded-xl p-3 space-y-1.5" style={{ background: 'var(--amber-bg)' }}>
          {batch.problem_groups.map((p) => (
            <p key={`${p.status}-${p.note}`} className="text-sm" style={{ color: 'var(--text-dark)' }}>
              <AlertTriangle className="w-3.5 h-3.5 inline mr-1" style={{ color: 'var(--amber)' }} />
              <b>{p.count} {p.count === 1 ? 'page' : 'pages'}:</b> {p.note || p.status}{p.where ? <span style={{ color: 'var(--text-mid)' }}> ({p.where})</span> : null}
            </p>
          ))}
        </div>
      )}

      <div className="space-y-2">
        {copies.map((c) => {
          const list = rosters[c.class_id] || [];
          const check = nameToCheck(c);        // Lulia read the name: shown beside its picture, and still the teacher's to change
          const groups = c.student_id && !check ? [] : whoseGroups({ classes, rosters, ownClassId: c.class_id, ownClassName: c.class_name, plain: c.plain, taken: takenFor(c, copies) });
          const note = noteBesideName(c);
          return (
            <div key={c.submission_id} className="rounded-xl p-3 flex flex-wrap items-center gap-3" style={{ border: '1px solid var(--border)', background: 'white' }}>
              <div className="flex-1 min-w-[180px]">
                <Link href={`/grades/${c.submission_id}`} className="text-sm font-bold underline-offset-2 hover:underline" style={{ color: 'var(--text-dark)' }}>{c.student_name || (c.plain ? 'A paper with no code' : 'Unknown student')}</Link>
                <div className="text-xs" style={{ color: 'var(--text-light)' }}>{c.class_name ? `${c.class_name} · ` : ''}{c.assignment_title}</div>
                {note && <div className="text-xs mt-1" style={{ color: 'var(--amber)' }}>{note}</div>}
                {check && <div className="text-xs mt-1" style={{ color: 'var(--text-mid)' }}>{READ_NAME_LINE}</div>}
              </div>
              {(!c.student_id || check) && c.name_picture && (
                <a href={c.name_picture} target="_blank" rel="noreferrer" title="Open the picture full size">
                  <img crossOrigin="use-credentials" src={c.name_picture} alt="Where the name is written on this paper" className="h-16 max-w-[300px] rounded-lg object-contain object-left bg-white" style={{ border: '1px solid var(--border)' }} />
                </a>
              )}
              {!c.student_id && c.plain && c.class_id && rosters[c.class_id] && !list.length && !groups.length && (
                <Link href={`/classes/${c.class_id}?tab=students`} className="text-xs font-bold" style={{ color: 'var(--coral)' }}>Add the class list to name it</Link>
              )}
              {(!c.student_id || check) && (
                <WhoseSelect
                  groups={groups} disabled={saving === c.submission_id} label={check ? 'Not right? Change it' : undefined}
                  onPick={(studentId) => assign(c.submission_id, studentId)}
                  className="rounded-xl px-2 py-1.5 text-xs outline-none" style={{ border: '1px solid var(--border)', color: 'var(--text-dark)' }}
                />
              )}
              {!c.student_id && c.plain && <LeaveOut busy={saving === c.submission_id} onLeave={() => leaveOut(c.submission_id)} />}
              <div className="text-sm font-bold" style={{ color: c.review_state === 'needs_you' ? 'var(--amber)' : 'var(--green-text)' }}>
                {c.percentage === null ? '–' : `${c.percentage}%`} <span className="font-normal" style={{ color: 'var(--text-light)' }}>({c.earned}/{c.possible})</span>
              </div>
              <span className="text-xs font-bold rounded-full px-2.5 py-1" style={(STATE_PILL[c.review_state] || STATE_PILL.needs_you)[1]}>
                {(STATE_PILL[c.review_state] || STATE_PILL.needs_you)[0]}
              </span>
            </div>
          );
        })}
      </div>
      {problem && <p role="alert" className="text-sm font-semibold" style={{ color: 'var(--red)' }}>{problem}</p>}
    </div>
  );
}

export default function ScanPage() {
  const { activeClassId, activeClass, classes } = useClassContext();
  const [batch, setBatch] = useState(null);
  const [phase, setPhase] = useState('tray'); // tray | grading | done
  const [tray, setTray] = useState(0);        // a new one for every new stack
  const [error, setError] = useState(null);
  const timer = useRef(null);

  // The stack's address is kept, so leaving this page or reloading it loses nothing.
  const show = useCallback((d) => {
    setBatch(d);
    const url = new URL(window.location.href);
    if (d && url.searchParams.get('batch') !== d.batch_id) {
      url.searchParams.set('batch', d.batch_id);
      window.history.replaceState(window.history.state, '', url);
    }
  }, []);

  const refresh = useCallback(async (batchId) => {
    const d = await apiFetch(`/api/v1/scan-batches/${batchId}`);
    show(d);
    return d;
  }, [show]);

  useEffect(() => () => clearTimeout(timer.current), []);

  const poll = useCallback((batchId) => {
    clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      try {
        const d = await refresh(batchId);
        if (d.status === 'done' || d.status === 'failed') { setPhase('done'); return; }
      } catch { /* a missed poll is retried */ }
      poll(batchId);
    }, 2000);
  }, [refresh]);

  const grading = useCallback((batchId) => { setError(null); setPhase('grading'); poll(batchId); }, [poll]);

  // Opened from a class folder's Scans tab, or again: a graded stack's results, or one still being put together.
  useEffect(() => {
    const batchId = new URLSearchParams(window.location.search).get('batch');
    if (!batchId) return;
    refresh(batchId).then((d) => {
      if (d.status === 'processing') grading(batchId);
      else setPhase(d.status === 'done' || d.status === 'failed' ? 'done' : 'tray');
    }).catch((e) => setError(message(e)));
  }, [refresh, grading]);

  function startOver() {
    clearTimeout(timer.current);
    setBatch(null); setError(null); setPhase('tray'); setTray((n) => n + 1);
    const url = new URL(window.location.href);
    url.searchParams.delete('batch');
    window.history.replaceState(window.history.state, '', url);
  }

  async function resolveClass(code, classId) {
    setError(null);
    try {
      await apiFetch(`/api/v1/scan-batches/${batch.batch_id}/resolve-class`, { method: 'POST', body: JSON.stringify({ code, class_id: classId }) });
      grading(batch.batch_id);
    } catch (e) { setError(message(e)); }
  }

  const busy = phase === 'grading';

  return (
    <div className="space-y-6 max-w-[1100px] mx-auto">
      <div>
        <h1 className="text-[28px] flex items-center gap-2" style={heading}><ScanLine className="w-6 h-6" style={{ color: 'var(--coral)' }} /> Scan &amp; Grade</h1>
        <p className="text-sm mt-1" style={{ color: 'var(--text-mid)' }}>
          Scan the whole pile, and every paper is graded and filed under its class and student.
        </p>
      </div>

      <PrintFirst classId={activeClassId} className={activeClass?.name} />

      <div style={card} className="p-5">
        <h2 className="text-[20px] flex items-center gap-2 mb-1" style={heading}><Upload className="w-5 h-5" style={{ color: 'var(--sage)' }} /> Scan the stack</h2>
        <p className="text-sm mb-3" style={{ color: 'var(--text-mid)' }}>
          Use the school copier&apos;s &ldquo;scan to PDF&rdquo;, any scanner, or photos of each page. If it scans one side at a time, scan the pile, turn it over, scan it again and add both files.
          Pages can be in any order and upside down, and one stack can hold more than one class. Grayscale at 300 dpi keeps light pencil readable.
        </p>
        {busy ? (
          <div className="rounded-2xl p-8 flex flex-col items-center" style={{ border: '2px dashed var(--coral-light)', background: 'white' }} role="status">
            <Loader2 className="w-8 h-8 animate-spin mb-3" style={{ color: 'var(--coral)' }} />
            <span className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>Grading the stack…</span>
            <span className="text-xs mt-1" style={{ color: 'var(--text-light)' }}>About 10 seconds a paper. You can leave this page; results are saved under Grades.</span>
          </div>
        ) : phase === 'done' ? (
          <button type="button" className={`action-secondary ${actionLayout}`} onClick={startOver}><Upload className="w-4 h-4" /> Scan another stack</button>
        ) : (
          <StackTray key={tray} batch={batch} onBatch={show} onGrading={grading} startOver={startOver} errorText={message} openClassId={activeClassId} />
        )}
        {error && <p className="text-sm mt-3" style={{ color: 'var(--red)' }}>{error}</p>}
      </div>

      {batch && phase === 'done' && (
        <div style={card} className="p-5">
          <h2 className="text-[20px] mb-3" style={heading}>Results</h2>
          <Results batch={batch} classes={classes} onAssigned={() => refresh(batch.batch_id)} onResolve={resolveClass} busy={busy} />
        </div>
      )}
    </div>
  );
}
