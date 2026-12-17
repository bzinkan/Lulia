'use client';
// Grade several (Phase 146): many Classroom assignments in one pass. The steps are the ones a single assignment has, in
// order: the teacher's own slides and Forms are set up (one chooser holds every slides file, another the Forms), the
// teacher checks each key in turn, one chooser holds every student's copy (turned in or not), and one button grades them all. Nothing is
// graded before its key is saved, and every grade is a draft until the teacher approves it (decision 40).
import GoogleIcon from '@/components/GoogleIcon';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowLeft, CheckCircle, Loader2, Sparkles, X } from 'lucide-react';
import OwnSlidesSetup from '@/components/grading/OwnSlidesSetup';
import { apiFetch } from '@/lib/api';
import { useLulia } from '@/components/lulia/LuliaContext';
import { googleJson, googleRequest, pickGoogleFiles, pickGoogleForms } from '@/lib/googleIntegrations';
import { integrationError } from '@/lib/integrationHandoff.mjs';
import {
  SLIDES_CHOOSER_NOTE, chooserTip, gradeEach, gradedSummary, inParts, isForm, setupFiles, setupForms, setupOutcome, setupRuns, severalApprovable, severalFiles,
  severalLine, severalNotTurnedInLine, severalRows, severalStages, splitKey, workKey,
} from '@/lib/classroomGrading.mjs';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)', borderRadius: 14 };
const heading = { color: 'var(--text-dark)' };
const primary = 'action-primary inline-flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-bold disabled:opacity-50';
const second = 'inline-flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-bold disabled:opacity-50';
const secondStyle = { background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' };
const TONES = {
  amber: { background: 'var(--amber-bg)', color: 'var(--amber)' },
  teal: { background: 'rgba(78,140,150,0.12)', color: 'var(--teal)' },
  green: { background: 'var(--green-bg)', color: 'var(--green-text)' },
  red: { background: 'transparent', color: 'var(--red)' },
  grey: { background: 'transparent', color: 'var(--text-light)' },
};
const COPIES_HEADING = 'Select every copy, then press Select';
const PART = 50;            // files in one chooser
const APPROVE_PART = 200;   // papers in one approval

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const workPath = (item) => `/classroom/work/${encodeURIComponent(item.course_id)}/${encodeURIComponent(item.coursework_id)}`;

async function eachFew(list, limit, work) {
  const queue = [...list];
  await Promise.all(Array.from({ length: Math.min(limit, queue.length) }, async () => {
    while (queue.length) await work(queue.shift());
  }));
}

/** The slides files Google lets Lulia open already (Phase 147). If Lulia cannot tell, none: the chooser then asks for
 *  every file, as it did before. */
async function openedAlready(fileIds) {
  if (!fileIds.length) return [];
  try {
    return (await googleJson('/classroom/work/opened', 'POST', { file_ids: fileIds })).opened || [];
  } catch {
    return [];
  }
}

function Note({ children, tone = 'plain' }) {
  return (
    <p role="status" className="text-[13px] rounded-xl px-3.5 py-2.5 mb-3"
      style={tone === 'bad' ? { background: 'var(--amber-bg)', color: 'var(--red)' }
        : tone === 'good' ? { background: 'var(--green-bg)', color: 'var(--green-text)' } : { ...card, color: 'var(--text-mid)' }}>
      {children}
    </p>
  );
}

function Connect({ text, label, onPress, product = 'classroom' }) {
  return (
    <div className="p-6 mb-3 text-center" style={card}>
      <p className="text-[14px] mb-3 max-w-[520px] mx-auto" style={{ color: 'var(--text-mid)' }}>{text}</p>
      <button type="button" className={primary} onClick={onPress}><GoogleIcon product={product} size={18} onColor /> {label}</button>
    </div>
  );
}

function Progress({ progress, onStop }) {
  if (!progress) return null;
  return (
    <div className="mt-3 flex flex-wrap items-center gap-3">
      <span className="inline-flex items-center gap-2 text-[13px]" style={heading}>
        <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> {progress.label} {Math.min(progress.done + 1, progress.total)} of {progress.total}…
      </span>
      {onStop && <button type="button" className={second} style={secondStyle} onClick={onStop}>Stop</button>}
      <span className="basis-full text-[12px]" style={{ color: 'var(--text-light)' }}>Keep this page open. If you leave, the rest wait for you here.</span>
    </div>
  );
}

/** Several of the class's Classroom assignments, graded in one pass. `keys` are "course.work" from the address. */
export default function GradeSeveral({ classId, keys, onBack, onOpen, onKeys, onAllow }) {
  const [items, setItems] = useState(null);
  const [missing, setMissing] = useState(0);
  const [details, setDetails] = useState({});
  const [failed, setFailed] = useState({});      // {key: why} for an assignment Lulia could not read or set up
  const [leftOut, setLeftOut] = useState({});    // {key: why}, left out by Lulia for a reason that stays
  const [closed, setClosed] = useState({});      // {key: {why}} from the last grading
  const [notGraded, setNotGraded] = useState({}); // {key: papers not graded in the last grading}
  const [error, setError] = useState(null);      // { code, message }
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');
  const [progress, setProgress] = useState(null);
  const [checked, setChecked] = useState(0);
  const [opened, setOpened] = useState(null);    // slides files Lulia can open already; null while Lulia asks Google
  const live = useRef(true);
  const stop = useRef(false);
  const read = useRef(new Set());   // assignments whose papers were asked for
  const wanted = useRef(keys);      // the address as it is now; leaving one out does not start the page again
  wanted.current = keys;
  const stepTop = useRef(null);
  const lulia = useLulia();

  // After a key is saved, the next key (or, after the last, the grading) is where the teacher looks. A key is
  // scrolled to again once it has loaded, because the page is shorter while it loads.
  const toStep = useCallback(() => stepTop.current?.scrollIntoView({ block: 'start' }), []);
  useEffect(() => { if (checked) toStep(); }, [checked, toStep]);

  const loadDetail = useCallback(async (item) => {
    const key = workKey(item);
    read.current.add(key);
    try {
      const d = await googleRequest(`${workPath(item)}?class_id=${encodeURIComponent(classId)}`);
      if (!live.current) return;
      setDetails((prev) => ({ ...prev, [key]: d }));
      setFailed((prev) => { const next = { ...prev }; delete next[key]; return next; });
    } catch (e) {
      const told = integrationError(e);
      if (!live.current) return;
      if (['classroom_roster_required', 'drive_required', 'reconnect', 'disconnected'].includes(told.code)) setError(told);
      setFailed((prev) => ({ ...prev, [key]: told.message }));
    }
  }, [classId]);

  /** Each one's copies, read again. */
  const loadDetails = useCallback((list) => eachFew(list.filter((item) => !item.setup), 3, loadDetail), [loadDetail]);
  /** Only the ones never read: an assignment that has just become ready. */
  const loadNew = useCallback((list) => loadDetails(list.filter((item) => !read.current.has(workKey(item)))), [loadDetails]);

  // The chosen assignments as the list has them now: where each one's setup stands.
  const loadItems = useCallback(async () => {
    const d = await googleRequest(`/classroom/work?class_id=${encodeURIComponent(classId)}`);
    const byKey = Object.fromEntries((d.work || []).map((item) => [workKey(item), item]));
    const chosen = wanted.current.map((key) => byKey[key]).filter(Boolean);
    if (live.current) { setItems(chosen); setMissing(wanted.current.length - chosen.length); }
    await loadNew(chosen);
    return chosen;
  }, [classId, loadNew]);

  useEffect(() => {
    live.current = true;
    stop.current = false;
    read.current = new Set();
    loadItems().catch((e) => { if (live.current) setError(integrationError(e)); });
    return () => { live.current = false; stop.current = true; };
  }, [loadItems]);

  async function run(name, work) {
    setBusy(name); setError(null); setNotice('');
    try { await work(); } catch (e) { if (live.current) setError(integrationError(e)); }
    if (live.current) { setBusy(''); setProgress(null); }
  }

  const stages = items ? severalStages(items, leftOut) : null;
  const readyKeys = stages ? stages.ready.map(workKey) : [];
  const readyDetails = Object.fromEntries(readyKeys.filter((key) => details[key]).map((key) => [key, details[key]]));

  // Google's chooser lists only the files Lulia cannot open yet, so the step counts only those, and a file chosen
  // before (on another visit, or for one assignment on its own) is not asked for again.
  const askable = (list) => [...setupFiles(list), ...list.filter((item) => isForm(item) && item.file_id).map((item) => item.file_id)];
  const setupKey = stages ? askable(stages.setup).join(',') : '';
  useEffect(() => {
    let current = true;
    setOpened(null);
    openedAlready(setupKey ? setupKey.split(',') : []).then((ids) => { if (current) setOpened(ids); });
    return () => { current = false; };
  }, [setupKey]);

  // 1. Every slides file not set up and not open to Lulia, in one chooser; then Lulia reads each one and drafts its
  // key. When Lulia can open them all, there is no chooser.
  const setUp = () => run('setup', async () => {
    const now = await openedAlready(askable(stages.setup));
    if (live.current) setOpened(now);
    const files = setupFiles(stages.setup, now);
    const quizzes = setupForms(stages.setup, now);
    let chosenForms = [];
    try {
      if (files.length && !(await pickGoogleFiles(files, 'Select every slides file, then press Select')).length) return;
      if (quizzes.length) {
        // Lulia finds which Form goes with which assignment, so they are all chosen at once.
        chosenForms = await pickGoogleForms(quizzes.length === 1
          ? `Select your Form for “${quizzes[0].title}”, then press Select`
          : `Select your ${quizzes.length} Forms, then press Select`);
        if (!chosenForms.length) return;
      }
    } catch (e) {
      const told = integrationError(e);
      setError({ code: told.code, message: e?.status ? told.message : 'Google’s chooser did not open. Try again.' });
      return;
    }
    const runs = setupRuns(stages.setup);
    setProgress({ label: runs.some(isForm) ? 'Reading your files' : 'Reading your slides', done: 0, total: runs.length });
    const out = await gradeEach(runs, {
      grade: (item) => googleJson(`${workPath(item)}/own`, 'POST', {
        class_id: classId, ...(isForm(item) ? { file_ids: chosenForms.slice(0, 40) } : {}),
      }),
      readError: integrationError,
      report: (id, result) => { if (live.current && result.state !== 'grading') setProgress((p) => p && { ...p, done: p.done + 1 }); },
      group: (item) => item.id, limit: 2,
    });
    if (!live.current) return;
    const told = setupOutcome(out.results);
    // Every assignment that gives the same file goes with it. They stay on the page, saying why, but leave the
    // address, so coming back from one assignment does not ask for them again.
    const runOf = Object.fromEntries(runs.map((r) => [r.file_id || r.id, r.id]));
    const gone = {};
    for (const item of stages.setup) {
      const why = told.leftOut[runOf[item.file_id || workKey(item)]];
      if (why) gone[workKey(item)] = why;
    }
    setLeftOut((prev) => ({ ...prev, ...gone }));
    const kept = keys.filter((key) => !gone[key]);
    if (kept.length && kept.length < keys.length) onKeys(kept);
    setFailed((prev) => {
      const next = { ...prev };
      for (const [key, result] of Object.entries(out.results)) {
        if (result.state === 'failed' && !gone[key]) next[key] = result.why;
        else delete next[key];
      }
      return next;
    });
    const parts = [];
    if (told.made) parts.push(`${plural(told.made, runs.some(isForm) ? 'key is' : 'slides file is', runs.some(isForm) ? 'keys are' : 'slides files are')} ready for you to check.`);
    if (told.unopened.length) parts.push(`Lulia still cannot open ${told.unopened.length}: choose ${told.unopened.length === 1 ? 'it' : 'them'} again, or leave ${told.unopened.length === 1 ? 'it' : 'them'} out.`);
    setNotice(parts.join(' '));
    if (out.ended) setError({ code: out.ended.code, message: out.ended.why });
    await loadItems();
  });

  // 2. Each key, checked by the teacher. Assignments that share it are ready once it is saved.
  const keySaved = (item) => {
    setChecked((n) => n + 1);
    setNotice(`The key for “${item.title}” is saved.`);
    const shared = (other) => workKey(other) === workKey(item) || (item.assignment_id && other.assignment_id === item.assignment_id);
    const now = items.filter(shared).map((other) => ({ ...other, setup: null }));
    setItems((prev) => prev.map((other) => (shared(other) ? { ...other, setup: null } : other)));
    loadDetails(now);
  };

  // 3. Every student's copy Google has not let Lulia open, in as few choosers as Google allows.
  const chooseCopies = () => run('copies', async () => {
    const parts = inParts(severalFiles(readyDetails), PART);
    for (let i = 0; i < parts.length; i += 1) {
      let picked;
      try {
        picked = await pickGoogleFiles(parts[i], parts.length > 1 ? `Part ${i + 1} of ${parts.length}: ${COPIES_HEADING}` : COPIES_HEADING);
      } catch (e) {
        const told = integrationError(e);
        setError({ code: told.code, message: e?.status ? told.message : 'Google’s chooser did not open. Try again.' });
        break;
      }
      if (!picked.length || !live.current) break;
    }
    const waiting = stages.ready.filter((item) => (details[workKey(item)]?.papers || []).some((p) => p.status === 'needs_file'));
    await loadDetails(waiting);
  });

  // 4. Every paper that can be graded, across the assignments, a few at a time.
  const gradeAll = () => run('grade', async () => {
    const rows = severalRows(readyDetails, readyKeys);
    stop.current = false;
    setClosed({}); setNotGraded({});
    setProgress({ label: 'Grading', done: 0, total: rows.length });
    const out = await gradeEach(rows, {
      grade: (row) => googleJson(`${workPath(splitKey(row.key))}/papers/${encodeURIComponent(row.submission)}/grade`, 'POST', { class_id: classId }),
      readError: integrationError,
      stopped: () => stop.current,
      report: (id, result) => { if (live.current && result.state !== 'grading') setProgress((p) => p && { ...p, done: p.done + 1 }); },
      group: (row) => row.key,
    });
    if (!live.current) return;
    const missed = {};
    for (const row of rows) if (out.results[row.id]?.state === 'failed') missed[row.key] = (missed[row.key] || 0) + 1;
    setClosed(out.closed);
    setNotGraded(missed);
    setNotice(gradedSummary(out));
    lulia?.refresh?.();
    await loadDetails(stages.ready);
  });

  const approveAll = () => run('approve', async () => {
    let approved = 0;
    let skipped = 0;
    for (const part of inParts(severalApprovable(readyDetails), APPROVE_PART)) {
      const r = await apiFetch('/api/v1/submissions/approve', { method: 'POST', body: JSON.stringify({ submission_ids: part }) });
      approved += r.approved?.length || 0;
      skipped += r.skipped?.length || 0;
    }
    setNotice(`${plural(approved, 'paper', 'papers')} approved.${skipped ? ` ${skipped} still need you.` : ''}`);
    lulia?.refresh?.();
    await loadDetails(stages.ready);
  });

  const leaveOut = (item) => {
    const rest = keys.filter((key) => key !== workKey(item));
    onKeys(rest);
    setItems((prev) => prev && prev.filter((other) => workKey(other) !== workKey(item)));
  };

  const back = (
    <button type="button" onClick={onBack} className="inline-flex items-center gap-1 text-[13px] mb-3" style={{ color: 'var(--text-mid)' }}>
      <ArrowLeft className="w-4 h-4" aria-hidden /> Classroom assignments
    </button>
  );

  const connect = error?.code === 'classroom_roster_required' ? (
    <Connect label="Allow class lists" onPress={() => onAllow('classroom', { roster: true })}
      text="To put each student's work with the right student, Lulia has to see who is in your Classroom course. Google asks you once. Names are matched to your class list in Lulia and never go to an AI service." />
  ) : error?.code === 'drive_required' ? (
    <Connect product="drive" label="Connect Google Drive" onPress={() => onAllow('drive')}
      text="Connect Google Drive with the same Google account you use for Classroom, so Lulia can open the files you choose." />
  ) : null;

  if (!items) {
    return (
      <>
        {back}
        {error ? (connect || <Note tone="bad">{error.message}</Note>) : (
          <p className="py-12 flex items-center justify-center gap-2 text-[14px]" style={{ color: 'var(--text-mid)' }}>
            <Loader2 className="w-5 h-5 animate-spin" aria-hidden /> Looking in Google Classroom…
          </p>
        )}
      </>
    );
  }

  const files = severalFiles(readyDetails);
  const rows = severalRows(readyDetails, readyKeys);
  const toApprove = severalApprovable(readyDetails);
  const lateLine = severalNotTurnedInLine(readyDetails);
  const readingDetails = stages.ready.some((item) => !details[workKey(item)] && !failed[workKey(item)]);
  const keyItem = stages.keys[0];

  let step = null;
  if (stages.setup.length) {
    const all = setupFiles(stages.setup);
    const asking = opened === null && askable(stages.setup).length > 0;
    const count = asking ? all.length : setupFiles(stages.setup, opened).length;
    const already = all.length - count;
    const quizzes = setupForms(stages.setup, opened || []);
    const ownForms = stages.setup.filter(isForm);
    const ownSlides = stages.setup.length - ownForms.length;
    const label = busy === 'setup' ? 'Setting up…'
      : asking ? (ownForms.length ? 'Checking your files…' : 'Checking your slides…')
        : count && quizzes.length ? 'Choose the files'
          : count ? `Choose the ${count === 1 ? 'slides file' : `${count} slides files`}`
            : quizzes.length ? `Choose the ${quizzes.length === 1 ? 'Form' : `${quizzes.length} Forms`}`
              : ownForms.length ? 'Read the questions' : 'Find the boxes';
    step = ownForms.length ? (
      <div className="p-5 mb-4" style={card}>
        <h3 className="text-[15px] font-bold mb-1" style={heading}>Set up your own {ownSlides ? 'slides and Forms' : ownForms.length === 1 ? 'Form' : 'Forms'}</h3>
        <p className="text-[13px] mb-2" style={{ color: 'var(--text-mid)' }}>
          Google lets Lulia open a file only after you choose it, and Lulia learns each one once.
          {count > 0 && quizzes.length > 0 && ' Two choosers open, one after the other: your slides, then your Forms.'}
          {count === 0 && quizzes.length === 0 && !asking && ' Lulia can open them all already, so there is nothing to choose.'}
        </p>
        {quizzes.length > 0 && (
          <>
            <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>Choose {quizzes.length === 1 ? 'the Form' : 'the Forms'} for:</p>
            <ul className="list-disc pl-5 mb-2 text-[13px] font-bold" style={heading}>
              {quizzes.map((item) => <li key={item.id}>{item.title}</li>)}
            </ul>
          </>
        )}
        <p className="text-[13px] mb-3" style={{ color: 'var(--text-mid)' }}>
          {chooserTip(Math.max(count, quizzes.length))} Lulia then takes each Form&apos;s own answer key{ownSlides ? ', finds the boxes on your slides,' : ''} and
          drafts any answer that is missing, for you to check.
        </p>
        <button type="button" className={primary} disabled={!!busy || asking} onClick={setUp}>
          {busy === 'setup' || asking ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden />
            : count || quizzes.length ? <GoogleIcon product={count && quizzes.length ? 'drive' : count ? 'slides' : 'forms'} size={18} onColor />
              : <Sparkles className="w-4 h-4" aria-hidden />}
          {label}
        </button>
        <Progress progress={busy === 'setup' ? progress : null} />
      </div>
    ) : (
      <div className="p-5 mb-4" style={card}>
        <h3 className="text-[15px] font-bold mb-1" style={heading}>Set up your own slides</h3>
        <p className="text-[13px] mb-3" style={{ color: 'var(--text-mid)' }}>
          {stages.setup.length === 1 ? 'One of these is your own slides' : `${stages.setup.length} of these are your own slides`}, so Lulia learns
          {stages.setup.length === 1 ? ' it' : ' each'} once.{' '}
          {asking ? 'Lulia is checking which of them it can open already.'
            : count ? <>
              Google lets Lulia open a file only after you choose it
              {already ? `. Lulia can open ${already === 1 ? 'one' : already} already, so the chooser opens on just the other ${count === 1 ? 'file' : count}`
                : `: the chooser opens on just ${count === 1 ? 'this file' : `these ${count} files`}`}.
              {' '}Select {count === 1 ? 'it' : count === 2 ? 'both' : 'them all'}, then press Select. {chooserTip(count)}
            </> : `Lulia can open ${all.length === 1 ? 'it' : 'them all'} already, so there is nothing to choose.`}
          {' '}Lulia then finds the boxes students type in and drafts a key for you to check. Boxes for a name are left out.
        </p>
        <button type="button" className={primary} disabled={!!busy || asking} onClick={setUp}>
          {busy === 'setup' || asking ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden />
            : count ? <GoogleIcon product="slides" size={18} onColor /> : <Sparkles className="w-4 h-4" aria-hidden />}
          {label}
        </button>
        <Progress progress={busy === 'setup' ? progress : null} />
      </div>
    );
  } else if (keyItem) {
    const total = checked + stages.keys.length;
    step = (
      <div className="mb-4 scroll-mt-4" ref={stepTop}>
        <div className="flex flex-wrap items-center gap-3 mb-2">
          <p className="flex-1 text-[13px] font-bold" style={heading}>
            <Sparkles className="w-4 h-4 inline mr-1" style={{ color: 'var(--coral)' }} aria-hidden />
            Check each key: {checked + 1} of {total}
          </p>
          <button type="button" className={second} style={secondStyle} onClick={() => leaveOut(keyItem)}>
            <X className="w-4 h-4" aria-hidden /> Leave this one out
          </button>
        </div>
        <OwnSlidesSetup key={workKey(keyItem)} path={workPath(keyItem)} classId={classId}
          saveLabel={stages.keys.length > 1 ? 'Save the key, then the next' : 'Save the key'} onSaved={() => keySaved(keyItem)}
          onShown={checked ? toStep : undefined} />
      </div>
    );
  } else {
    step = (
      <div className="p-5 mb-4 scroll-mt-4" style={card} ref={stepTop}>
        {files.length > 0 && (
          <div className="mb-4 rounded-xl px-3.5 py-3 flex flex-wrap items-center gap-3" style={{ background: 'var(--amber-bg)' }}>
            <p className="flex-1 min-w-[240px] text-[13px]" style={heading}>
              <b>Lulia cannot open {files.length === 1 ? 'one copy' : `${files.length} copies`} yet.</b> Google lets Lulia open a student&apos;s
              copy only after you choose it. The chooser opens on just these files{files.length > PART ? `, ${PART} at a time` : ''}:
              select them all, then press Select. {chooserTip(Math.min(files.length, PART))}
              <span className="block mt-1">{SLIDES_CHOOSER_NOTE}</span>
            </p>
            <button type="button" className={primary} disabled={!!busy} onClick={chooseCopies}>
              {busy === 'copies' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <GoogleIcon product="drive" size={18} onColor />}
              Choose the {files.length === 1 ? 'copy' : 'copies'}
            </button>
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2">
          {rows.length > 0 && (
            <button type="button" className={primary} disabled={!!busy || readingDetails} onClick={gradeAll}>
              {busy === 'grade' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <CheckCircle className="w-4 h-4" aria-hidden />}
              Grade {plural(rows.length, 'paper', 'papers')}{readyKeys.length > 1 ? ` in ${new Set(rows.map((r) => r.key)).size} assignments` : ''}
            </button>
          )}
          {toApprove.length > 0 && (
            <button type="button" className={rows.length ? second : primary} style={rows.length ? secondStyle : undefined} disabled={!!busy} onClick={approveAll}>
              {busy === 'approve' && <Loader2 className="w-4 h-4 animate-spin" aria-hidden />} Approve the {toApprove.length} ready
            </button>
          )}
          {!rows.length && !toApprove.length && !files.length && !readingDetails && (
            <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
              Nothing is waiting to be graded. Open an assignment to review its papers or send scores to Classroom.
            </p>
          )}
          {readingDetails && (
            <span className="inline-flex items-center gap-2 text-[13px]" style={{ color: 'var(--text-mid)' }}>
              <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> Reading each assignment&apos;s work…
            </span>
          )}
        </div>
        {lateLine && <p className="text-[12.5px] mt-2" style={{ color: 'var(--text-mid)' }}>{lateLine}</p>}
        <Progress progress={busy === 'grade' ? progress : null} onStop={() => { stop.current = true; }} />
      </div>
    );
  }

  return (
    <>
      {back}
      <div className="p-5 mb-4" style={card}>
        <h2 className="font-serif text-[20px] leading-tight" style={heading}>Grading {plural(items.length, 'assignment', 'assignments')}</h2>
        <p className="text-[13px] mt-1 mb-3" style={{ color: 'var(--text-mid)' }}>
          Lulia takes them in order: your own slides and Forms are set up first, you check each key, then every student&apos;s
          work is graded, turned in or not. Each grade is a draft until you approve it.
        </p>
        <ul>
          {items.map((item) => {
            const key = workKey(item);
            const line = severalLine(item, { detail: details[key], failed: failed[key], closed: closed[key], leftOut: leftOut[key], notGraded: notGraded[key] });
            return (
              <li key={key} className="py-2.5 flex flex-wrap items-center gap-3" style={{ borderTop: '1px solid var(--border)' }}>
                <span className="flex-1 min-w-[200px]">
                  <span className="block text-[14px] font-bold" style={heading}>{item.title}</span>
                  <span className="inline-block rounded-full px-2 py-0.5 mt-0.5 text-[12px] font-bold" style={TONES[line.tone]}>{line.text}</span>
                </span>
                <span className="flex items-center gap-3 text-[12.5px]">
                  {!item.setup && !leftOut[key] && (
                    <button type="button" disabled={!!busy} onClick={() => onOpen(item)} className="font-bold underline disabled:opacity-50" style={{ color: 'var(--coral)' }}>Open</button>
                  )}
                  <button type="button" disabled={!!busy} onClick={() => leaveOut(item)} className="underline disabled:opacity-50" style={{ color: 'var(--text-mid)' }}>{leftOut[key] ? 'Remove' : 'Leave out'}</button>
                </span>
              </li>
            );
          })}
        </ul>
        {missing > 0 && (
          <p className="text-[12.5px] mt-2" style={{ color: 'var(--text-light)' }}>
            {missing === 1 ? 'One assignment you chose is' : `${missing} assignments you chose are`} no longer in this class&apos;s Classroom courses.
          </p>
        )}
      </div>

      {connect || (error && <Note tone="bad">{error.message}</Note>)}
      {notice && <Note tone="good">{notice}</Note>}
      {items.length ? step : <Note>No assignment is left to grade. Go back to choose others.</Note>}
    </>
  );
}
