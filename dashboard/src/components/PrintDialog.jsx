'use client';
import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import Link from 'next/link';
import {
  AlertTriangle, CheckCircle, ExternalLink, FileText, Loader2, Printer, UserCheck, Users, X,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { chosenIds, namesLine, resultLine, studentName } from '@/lib/printChoices.mjs';
import { useClassContext } from '@/components/ClassContext';

const PREFS_KEY = 'lulia.print.prefs';

function readPrefs() {
  try {
    return JSON.parse(window.localStorage.getItem(PREFS_KEY)) || {};
  } catch {
    return {};
  }
}

function errorText(err) {
  return plainError(err, "Lulia couldn't get this ready to print. Try again in a moment.");
}

/**
 * Every print of a student copy comes through here: it asks which class, and the
 * scan code on the page carries that class, so the stack files itself later.
 * `prepare(classId)` makes the assignment first when there is none yet (a Library
 * sheet). `beforePrint(id)` may return a note to show after printing.
 * `defaultStudentIds` opens it on "Only the students I choose" with those ticked
 * (a reprint for a student, Phase 151).
 */
export default function PrintDialog({
  assignmentId, title, defaultClassId, defaultStudentIds, download = false, prepare, beforePrint, onClose, onPrinted,
}) {
  const { classes, activeClassId } = useClassContext();
  const [classId, setClassId] = useState(defaultClassId || activeClassId || classes[0]?.class_id || '');
  const touched = useRef(false);
  const [options, setOptions] = useState(null);
  const [roster, setRoster] = useState(null);
  const [rosterFailed, setRosterFailed] = useState(false);
  const [rosterTry, setRosterTry] = useState(0);
  const [kind, setKind] = useState(defaultStudentIds?.length ? 'students' : 'class_set');
  const [chosen, setChosen] = useState(() => new Set(defaultStudentIds || []));
  const [duplex, setDuplex] = useState(false);
  const [spares, setSpares] = useState(3);
  const [count, setCount] = useState(25);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const [note, setNote] = useState(null);

  useEffect(() => {
    const prefs = readPrefs();
    if (!defaultStudentIds?.length && (prefs.kind === 'class_set' || prefs.kind === 'master')) setKind(prefs.kind);
    if (typeof prefs.duplex === 'boolean') setDuplex(prefs.duplex);
    if (Number.isInteger(prefs.spares)) setSpares(prefs.spares);
  }, []);

  useEffect(() => {
    function onKey(e) { if (e.key === 'Escape') onClose(); }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  // A sheet already filed under a class prints for that class unless the teacher changes it.
  useEffect(() => {
    if (!assignmentId) return undefined;
    let live = true;
    apiFetch(`/api/v1/assignments/${assignmentId}/print-options`)
      .then((d) => {
        if (!live) return;
        setOptions(d);
        const target = defaultClassId || d.class_id;
        if (target && !touched.current && classes.some(c => c.class_id === target)) setClassId(target);
      })
      .catch(() => { if (live) setOptions({ can_code: true }); });
    return () => { live = false; };
  }, [assignmentId, classes, defaultClassId]);

  // A class list that could not be read is not an empty one: asking "how many students?" then would print numbered
  // copies for a class that has names (Phase 141). The dialog says so and waits for the list.
  useEffect(() => {
    if (!classId) { setRoster([]); setRosterFailed(false); return undefined; }
    let live = true;
    setRoster(null); setRosterFailed(false);
    apiFetch(`/api/v1/classes/${classId}/students`)
      .then((d) => { if (live) setRoster(d.students || []); })
      .catch(() => { if (live) setRosterFailed(true); });
    return () => { live = false; };
  }, [classId, rosterTry]);

  const canCode = options?.can_code !== false;
  const noList = roster !== null && roster.length === 0;
  const className = useMemo(() => classes.find((c) => c.class_id === classId)?.name || '', [classes, classId]);
  const size = noList ? Number(count) || 0 : roster?.length || 0;
  const countOk = !noList || !canCode || (Number.isInteger(Number(count)) && Number(count) >= 1 && Number(count) <= 99);
  const finishFirst = !!options?.finish_first;   // a teacher's own sheet still to be checked (Phase 128)
  // A master to photocopy needs no class list, so it can still be printed when the list did not load.
  const listKnown = roster !== null || (rosterFailed && kind === 'master');
  const picked = chosenIds(roster, [...chosen]);
  const pickedNames = (roster || []).filter((s) => chosen.has(s.student_id)).map(studentName);
  const someOk = kind !== 'students' || picked.length > 0;
  const ready = !!classId && listKnown && countOk && someOk && !busy && !finishFirst;

  function toggle(studentId) {
    setChosen((now) => {
      const next = new Set(now);
      if (next.has(studentId)) next.delete(studentId); else next.add(studentId);
      return next;
    });
  }

  async function submit() {
    setBusy(true); setError(null);
    // Opened during the click, so a pop-up blocker lets the PDF through after the wait.
    const tab = window.open('about:blank', '_blank');
    try {
      const id = assignmentId || await prepare(classId);
      const before = beforePrint ? await beforePrint(id) : null;
      const r = await apiFetch(`/api/v1/assignments/${id}/print`, {
        method: 'POST',
        body: JSON.stringify({
          class_id: classId,
          kind,
          ...(kind === 'students' ? { student_ids: picked } : {}),
          duplex,
          spares: kind === 'class_set' ? spares : 0,
          student_count: canCode && noList ? Number(count) : undefined,
          download,
        }),
      });
      if (tab) {
        tab.opener = null;
        tab.location.href = r.pdf_url;
      }
      try {
        // A print for some students is a one-off: the next print still opens on the class's usual choice.
        const usual = kind === 'students' ? readPrefs().kind : kind;
        window.localStorage.setItem(PREFS_KEY, JSON.stringify({ kind: usual, duplex, spares }));
      } catch { /* storage unavailable */ }
      setNote(before || null);
      setResult(r);
      onPrinted?.(r);
    } catch (e) {
      if (tab) tab.close();
      setError(errorText(e));
    }
    setBusy(false);
  }

  if (typeof document === 'undefined') return null;

  const field = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };
  const choice = (active) => ({
    border: `1.5px solid ${active ? 'var(--teal)' : 'var(--border)'}`,
    background: active ? 'rgba(78,140,150,0.08)' : 'white',
  });

  return createPortal(
    <div className="fixed inset-0 z-[120] flex items-center justify-center p-4" style={{ background: 'rgba(61,43,31,0.45)' }} onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Print ${title || 'this sheet'}`}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-[460px] max-h-[92vh] overflow-y-auto rounded-2xl"
        style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', boxShadow: '0 20px 60px var(--shadow-md)' }}
      >
        <header className="flex items-start gap-3 px-5 pt-4 pb-3" style={{ borderBottom: '1px solid var(--border)' }}>
          <Printer className="w-5 h-5 mt-1 shrink-0" style={{ color: 'var(--coral)' }} />
          <div className="flex-1 min-w-0">
            <h2 className="font-serif text-[20px] leading-tight" style={{ color: 'var(--text-dark)' }}>Print for a class</h2>
            {title && <p className="text-[12.5px] truncate" style={{ color: 'var(--text-mid)' }}>{title}</p>}
          </div>
          <button type="button" aria-label="Close" onClick={onClose} className="p-1 rounded-lg" style={{ color: 'var(--text-light)' }}>
            <X className="w-4 h-4" />
          </button>
        </header>

        {result ? (
          <div className="px-5 py-4 space-y-3">
            <p className="flex items-start gap-2 text-[14px] font-bold" style={{ color: 'var(--text-dark)' }}>
              {result.coded
                ? <CheckCircle className="w-4.5 h-4.5 mt-0.5 shrink-0" style={{ color: 'var(--sage)' }} />
                : <AlertTriangle className="w-4.5 h-4.5 mt-0.5 shrink-0" style={{ color: 'var(--amber)' }} />}
              {result.coded ? `Ready for ${result.class_name || 'your class'}` : 'Printed without a scan code'}
            </p>
            <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>{resultLine(result, pickedNames)}</p>
            {result.coded && (
              <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
                When you scan the stack, these papers go to {result.class_name || 'this class'} on their own.
              </p>
            )}
            {result.filed && <p className="text-[12.5px]" style={{ color: 'var(--text-light)' }}>This sheet is now filed in {result.class_name}.</p>}
            {note && <p className="text-[12.5px] rounded-lg px-3 py-2" style={{ background: 'var(--amber-bg)', color: 'var(--amber)' }}>{note}</p>}
            <div className="flex items-center gap-2 pt-1">
              <a href={result.pdf_url} target="_blank" rel="noopener noreferrer" className="action-primary flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-[13px] font-bold">
                <ExternalLink className="w-4 h-4" /> Open the PDF
              </a>
              <button type="button" onClick={onClose} className="rounded-xl px-3.5 py-2 text-[13px] font-bold" style={{ border: '1px solid var(--border)', color: 'var(--text-mid)' }}>Done</button>
            </div>
          </div>
        ) : classes.length === 0 ? (
          <div className="px-5 py-5">
            <p className="text-[13.5px] mb-3" style={{ color: 'var(--text-mid)' }}>Add a class first, so this sheet knows where its papers belong.</p>
            <Link href="/environments" className="action-primary inline-block rounded-xl px-3.5 py-2 text-[13px] font-bold">Add a class</Link>
          </div>
        ) : (
          <div className="px-5 py-4 space-y-4">
            <label className="block">
              <span className="block text-[13px] font-bold mb-1" style={{ color: 'var(--text-dark)' }}>Which class is this for?</span>
              <select
                value={classId}
                onChange={(e) => { touched.current = true; setClassId(e.target.value); }}
                className="w-full rounded-xl px-3 py-2 text-[14px] outline-none"
                style={field}
              >
                {classes.map((c) => <option key={c.class_id} value={c.class_id}>{c.name}</option>)}
              </select>
            </label>

            {!canCode ? (
              <p className="flex items-start gap-2 text-[13px] rounded-xl px-3 py-2.5" style={{ background: 'var(--amber-bg)', color: 'var(--amber)' }}>
                <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
                <span>{options.reason}{finishFirst && <> <Link href={`/assignments/${assignmentId}`} className="font-bold underline">Open the sheet</Link></>}</span>
              </p>
            ) : (
              <>
                {rosterFailed && (
                  <p role="alert" className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] rounded-xl px-3 py-2.5" style={{ background: 'var(--amber-bg)', color: 'var(--amber)' }}>
                    <AlertTriangle className="w-4 h-4 shrink-0" />
                    <span>Lulia couldn&apos;t load {className || 'this class'}&apos;s class list.</span>
                    <button type="button" onClick={() => setRosterTry((n) => n + 1)} className="font-bold underline underline-offset-2">Try again</button>
                  </p>
                )}
                {noList && (
                  <label className="block rounded-xl px-3 py-2.5" style={{ background: 'var(--cream)' }}>
                    <span className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>How many students are in {className || 'this class'}?</span>
                    <span className="block text-[12px] mb-1.5" style={{ color: 'var(--text-mid)' }}>Lulia numbers them 1 to {Number(count) || 'N'}. You can add names later, or never.</span>
                    <input
                      aria-label="How many students" type="number" min="1" max="99" value={count}
                      onChange={(e) => setCount(e.target.value)}
                      className="w-20 rounded-lg px-2 py-1 text-[14px] text-center outline-none" style={field}
                    />
                  </label>
                )}

                <div role="radiogroup" aria-label="What to print" className="space-y-2">
                  <button type="button" role="radio" aria-checked={kind === 'class_set'} onClick={() => setKind('class_set')} className="w-full text-left rounded-xl px-3 py-2.5 flex gap-2.5" style={choice(kind === 'class_set')}>
                    <Users className="w-4 h-4 mt-0.5 shrink-0" style={{ color: 'var(--teal)' }} />
                    <span>
                      <span className="block text-[13.5px] font-bold" style={{ color: 'var(--text-dark)' }}>A copy for each student</span>
                      <span className="block text-[12px]" style={{ color: 'var(--text-mid)' }}>
                        {rosterFailed ? 'The class list did not load.' : roster === null ? 'Checking the class list…' : `${size} copies, each with its own code. Nothing to fill in.`}
                      </span>
                    </span>
                  </button>
                  {!noList && (
                    <div className="rounded-xl" style={choice(kind === 'students')}>
                      <button type="button" role="radio" aria-checked={kind === 'students'} onClick={() => setKind('students')} className="w-full text-left px-3 py-2.5 flex gap-2.5">
                        <UserCheck className="w-4 h-4 mt-0.5 shrink-0" style={{ color: 'var(--teal)' }} />
                        <span>
                          <span className="block text-[13.5px] font-bold" style={{ color: 'var(--text-dark)' }}>Only the students I choose</span>
                          <span className="block text-[12px]" style={{ color: 'var(--text-mid)' }}>
                            {picked.length
                              ? (picked.length === 1 ? `A copy for ${namesLine(pickedNames)}, with their own code.`
                                : `${picked.length} copies for ${namesLine(pickedNames)}, each with their own code.`)
                              : 'A copy for a student who was away or lost theirs, with their own code.'}
                          </span>
                        </span>
                      </button>
                      {kind === 'students' && (
                        <div className="px-3 pb-2.5">
                          {rosterFailed ? (
                            <p className="text-[12px]" style={{ color: 'var(--amber)' }}>The class list did not load.</p>
                          ) : roster === null ? (
                            <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>Checking the class list…</p>
                          ) : (
                            <div role="group" aria-label="Students to print for" className="max-h-44 overflow-y-auto rounded-lg bg-white px-2 py-1" style={{ border: '1px solid var(--border)' }}>
                              {roster.map((s) => (
                                <label key={s.student_id} className="flex items-center gap-2 py-1 text-[13px]" style={{ color: 'var(--text-dark)' }}>
                                  <input type="checkbox" checked={chosen.has(s.student_id)} onChange={() => toggle(s.student_id)} />
                                  <span className="w-6 text-right text-[11.5px]" style={{ color: 'var(--text-light)' }}>{s.class_number}</span>
                                  {studentName(s)}
                                </label>
                              ))}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                  <button type="button" role="radio" aria-checked={kind === 'master'} onClick={() => setKind('master')} className="w-full text-left rounded-xl px-3 py-2.5 flex gap-2.5" style={choice(kind === 'master')}>
                    <FileText className="w-4 h-4 mt-0.5 shrink-0" style={{ color: 'var(--coral)' }} />
                    <span>
                      <span className="block text-[13.5px] font-bold" style={{ color: 'var(--text-dark)' }}>One master to photocopy</span>
                      <span className="block text-[12px]" style={{ color: 'var(--text-mid)' }}>Students fill in the bubbles for their class number.</span>
                    </span>
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
                  <label className="flex items-center gap-1.5">
                    <input type="checkbox" checked={duplex} onChange={(e) => setDuplex(e.target.checked)} /> I print on both sides
                  </label>
                  {kind === 'class_set' && (
                    <label className="flex items-center gap-1.5">
                      <input
                        aria-label="Spare copies" type="number" min="0" max="20" value={spares}
                        onChange={(e) => setSpares(Math.max(0, Math.min(20, parseInt(e.target.value, 10) || 0)))}
                        className="w-12 rounded-lg px-1 py-0.5 text-center outline-none" style={field}
                      /> spare copies
                    </label>
                  )}
                </div>
              </>
            )}

            {error && <p className="text-[13px]" style={{ color: 'var(--red)' }}>{error}</p>}

            <button
              type="button" disabled={!ready} onClick={submit}
              className="action-primary w-full flex items-center justify-center gap-2 rounded-xl py-2.5 text-[14px] font-extrabold"
            >
              {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Printer className="w-4 h-4" />}
              {busy ? 'Getting it ready…' : download ? 'Download PDF' : 'Print'}
            </button>
          </div>
        )}
      </div>
    </div>,
    document.body,
  );
}
