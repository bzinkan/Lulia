'use client';
// Grade from Classroom (Phase 126). Student slides and Google Forms quizzes the class did on Google Classroom: pick the
// assignment, let Lulia open each student's copy, turned in or not (Google asks the teacher to choose them), and each
// copy becomes a draft grade to review and approve. A Forms quiz (Phase 205) is graded from the Form's responses: there
// is nothing to choose, and the teacher says whose a response is when its name does not. Approved scores can go back to
// Classroom as draft grades. Writing in a Google Doc gets comments, not a grade (WritingFeedback).
import GoogleIcon from '@/components/GoogleIcon';
import { googleProductForUrl } from '@/lib/googleProducts.mjs';
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { AlertTriangle, ArrowLeft, CheckCircle, ExternalLink, KeyRound, ListChecks, Loader2, RefreshCw } from 'lucide-react';
import GradeSeveral from '@/components/grading/GradeSeveral';
import FormResponses from '@/components/grading/FormResponses';
import OwnSlidesSetup from '@/components/grading/OwnSlidesSetup';
import WritingFeedback from '@/components/grading/WritingFeedback';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { useLulia } from '@/components/lulia/LuliaContext';
import { connectAndReturn, googleJson, googleRequest, loadGoogleProviders, pickGoogleFiles } from '@/lib/googleIntegrations';
import { allowedGoogleUrl, integrationError } from '@/lib/integrationHandoff.mjs';
import {
  MAX_SEVERAL, SLIDES_CHOOSER_NOTE, approvable, choosable, chooserTip, filesToChoose, gradable, gradeEach, gradedSummary, isForm, notTurnedInCopy, notTurnedInLine,
  newSubmissions, openedNote, readKeys, rowState, scoresSummary, unsent,
  workKey, workLine, workSummary,
} from '@/lib/classroomGrading.mjs';
import { isDoc } from '@/lib/writingFeedback.mjs';
import { QuizWatch, SlidesChecks, WatchStatus, submissionCount } from './WorkWatch';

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

function day(iso) {
  return iso ? new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '';
}

function GoogleLink({ url, children }) {
  const safe = allowedGoogleUrl(url);
  return safe ? (
    <a href={safe} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 underline" style={{ color: 'var(--teal)' }}>
      <GoogleIcon product={googleProductForUrl(safe)} size={16} /> {children} <ExternalLink className="w-3 h-3" aria-hidden />
    </a>
  ) : null;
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

/** Something Google still has to allow, with the button that asks. */
function Connect({ text, label, onPress, busy, product = 'classroom' }) {
  return (
    <div className="p-6 text-center" style={card}>
      <p className="text-[14px] mb-3 max-w-[520px] mx-auto" style={{ color: 'var(--text-mid)' }}>{text}</p>
      <button type="button" className={primary} disabled={busy} onClick={onPress}>
        {busy ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <GoogleIcon product={product} size={18} onColor />} {label}
      </button>
    </div>
  );
}

function acceptSlidesChecks(classId) {
  return googleJson('/classroom/work/slides-consent', 'PUT', { class_id: classId });
}

// Turning on Classroom quiz alerts never opts this class into direct Forms checks.
function saveClassWatch(classId, enabled, formsEnabled = false) {
  return googleJson('/classroom/work/watch', 'PUT', {
    class_id: classId, enabled, forms_enabled: enabled && formsEnabled,
  });
}

function WorkList({ classId, onOpen, onGradeSeveral }) {
  const [data, setData] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const lulia = useLulia();
  const [picking, setPicking] = useState(false);
  const [chosen, setChosen] = useState(() => new Set());
  const url = `/classroom/work?class_id=${encodeURIComponent(classId)}`;
  useEffect(() => {
    let current = true;
    googleRequest(url)
      .then((d) => { if (current) setData(d); })
      .catch((e) => { if (current) setError(integrationError(e)); });
    return () => { current = false; };
  }, [url]);

  async function saveAlerts(save, kind) {
    setSaving(true);
    setError(null);
    try {
      const saved = await save();
      // Keep unaffected assignments visible, even if the list reload fails.
      setData((d) => ({ ...d, ...saved, work: d.work.map(item =>
        item.kind === kind ? { ...item, watch: null } : item) }));
      lulia?.refresh?.();
      if (kind === 'slides' || saved.watch_enabled) setData(await googleRequest(url));
    } catch (e) {
      setError(integrationError(e));
    } finally {
      setSaving(false);
    }
  }

  if (!data) {
    return error ? <Note tone="bad">{error.message}</Note> : (
      <p className="py-12 flex items-center justify-center gap-2 text-[14px]" style={{ color: 'var(--text-mid)' }}>
        <Loader2 className="w-5 h-5 animate-spin" aria-hidden /> Looking in Google Classroom…
      </p>
    );
  }
  const controls = (
    <>
      {data.linked && <SlidesChecks data={data} disabled={saving}
        onAccept={() => saveAlerts(() => acceptSlidesChecks(classId), 'slides')} />}
      {(data.linked || data.watch_enabled) && <QuizWatch data={data} saving={saving} disabled={saving}
        onChange={(enabled, forms) => saveAlerts(() => saveClassWatch(classId, enabled, forms), 'form')} />}
      {error && <Note tone="bad">{error.message}</Note>}
    </>
  );
  if (!data.linked) return (
    <>
      {controls}
      <Note>
        No Google Classroom course is linked to {data.class_name}. <Link href="/settings" className="underline font-bold" style={{ color: 'var(--coral)' }}>Link your courses in Settings</Link>.
      </Note>
    </>
  );
  if (!data.work.length) return (
    <>
      {controls}
      <Note>
        No assignment in this class&apos;s Classroom courses has work Lulia can grade yet. Lulia grades Google Forms quizzes,
        and Google Slides assigned with &ldquo;Make a copy for each student&rdquo;: its own and yours.
        {data.writing && ' It drafts feedback on writing in Google Docs assigned the same way.'}
      </Note>
    </>
  );
  const all = choosable(data.work).map(workKey);
  const everyOne = all.length > 0 && all.every((key) => chosen.has(key));
  const toggle = (key) => setChosen((prev) => {
    const next = new Set(prev);
    if (next.has(key)) next.delete(key); else next.add(key);
    return next;
  });
  const go = () => onGradeSeveral(data.work.map(workKey).filter((key) => chosen.has(key)).slice(0, MAX_SEVERAL));
  return (
    <>
      {controls}
      {data.work.length > 1 && (
        <div className="flex flex-wrap items-center gap-2 mb-3">
          <p className="flex-1 text-[13px]" style={{ color: 'var(--text-mid)' }}>
            {picking ? 'Tick the assignments to grade together.' : `${data.work.length} assignments`}
          </p>
          {picking ? (
            <>
              <button type="button" className={second} style={secondStyle} disabled={!all.length}
                onClick={() => setChosen(everyOne ? new Set() : new Set(all))}>
                {everyOne ? 'Clear' : `Select all with student work (${all.length})`}
              </button>
              <button type="button" className={second} style={secondStyle} onClick={() => { setPicking(false); setChosen(new Set()); }}>Cancel</button>
            </>
          ) : (
            <button type="button" className={second} style={secondStyle} onClick={() => setPicking(true)}>
              <ListChecks className="w-4 h-4" aria-hidden /> Grade several
            </button>
          )}
        </div>
      )}
      <ul className="space-y-2">
        {data.work.map((item) => {
          const key = workKey(item);
          const inside = (
            <>
              {picking && !isDoc(item) && (
                <input type="checkbox" checked={chosen.has(key)} onChange={() => toggle(key)} className="w-4 h-4"
                  aria-label={`Grade ${item.title}`} />
              )}
              <GoogleIcon product={isForm(item) ? 'forms' : isDoc(item) ? 'docs' : 'slides'} size={22} />
              <span className="flex-1 min-w-[200px]">
                <span className="block text-[15px] font-bold" style={heading}>{item.title}</span>
                <span className="block text-[12.5px]" style={{ color: 'var(--text-light)' }}>{item.course}{item.due ? ` · due ${day(item.due)}` : ''}</span>
                <WatchStatus watch={item.watch} consentRequired={data.slides_consent_required} />
              </span>
              <span className="text-[13px] text-right" style={{ color: 'var(--text-mid)' }}>
                {item.total == null ? (isForm(item) ? 'Open to see the responses' : 'Open to see the copies') : <><b style={heading}>{item.turned_in}</b> of {item.total} turned in{openedNote(item)}</>}
                <span className="block text-[12px]" style={{ color: item.setup ? 'var(--coral)' : 'var(--text-light)', fontWeight: item.setup ? 700 : 400 }}>
                  {workLine(item)}
                </span>
              </span>
            </>
          );
          return (
            <li key={key}>
              {picking && !isDoc(item) ? (
                <label className="w-full p-4 flex flex-wrap items-center gap-3 cursor-pointer"
                  style={{ ...card, ...(chosen.has(key) ? { borderColor: 'var(--coral)' } : {}) }}>
                  {inside}
                </label>
              ) : (
                <button type="button" disabled={saving} onClick={() => onOpen(item)} className="w-full text-left p-4 flex flex-wrap items-center gap-3" style={card}>
                  {inside}
                </button>
              )}
            </li>
          );
        })}
      </ul>
      {picking && (
        <div className="sticky bottom-4 mt-4 p-3 flex flex-wrap items-center gap-3" style={{ ...card, boxShadow: '0 6px 24px rgba(0,0,0,0.12)' }}>
          <p className="flex-1 text-[13px]" style={heading}>
            {chosen.size ? <><b>{chosen.size}</b> chosen. Your own slides and Forms are set up first, then everything is graded together.</> : 'Nothing chosen yet.'}
          </p>
          <button type="button" className={primary} disabled={!chosen.size || saving} onClick={go}>
            <CheckCircle className="w-4 h-4" aria-hidden /> Grade the {chosen.size || ''} chosen
          </button>
        </div>
      )}
    </>
  );
}

function Work({ classId, courseId, workId, onBack, onAllow, backLabel = 'Classroom assignments' }) {
  const path = `/classroom/work/${encodeURIComponent(courseId)}/${encodeURIComponent(workId)}`;
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState(null);       // { code, message }
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');
  const [results, setResults] = useState({});
  const [progress, setProgress] = useState(null);
  const [kept, setKept] = useState([]);
  const [editingKey, setEditingKey] = useState(false);
  const live = useRef(true);
  const stop = useRef(false);
  const lulia = useLulia();

  const load = useCallback(async () => {
    const d = await googleRequest(`${path}?class_id=${encodeURIComponent(classId)}`);
    if (live.current) setDetail(d);
    return d;
  }, [path, classId]);

  useEffect(() => {
    live.current = true;
    setDetail(null); setError(null); setNotice(''); setResults({}); setKept([]);
    load().catch((e) => { if (live.current) setError(integrationError(e)); });
    return () => { live.current = false; stop.current = true; };
  }, [load]);

  async function run(name, work) {
    setBusy(name); setError(null); setNotice(''); setKept([]);
    try { await work(); } catch (e) { if (live.current) setError(integrationError(e)); }
    if (live.current) setBusy('');
  }

  const reload = () => run('reload', async () => {
    setResults({});
    await load();
    lulia?.refresh?.();
  });

  const acceptSlides = () => run('consent', async () => {
    const saved = await acceptSlidesChecks(classId);
    if (!live.current) return;
    setDetail((d) => ({ ...d, ...saved }));
    lulia?.refresh?.();
    await load();
  });

  const changeClassWatch = (enabled, formsEnabled) => run('watch', async () => {
    const saved = await saveClassWatch(classId, enabled, formsEnabled);
    if (!live.current) return;
    // A change of source invalidates the previous review version and row markers.
    setDetail((d) => ({
      ...d, ...saved, watch: null, papers: d.papers.map(row => ({ ...row, new_submission: null })),
    }));
    lulia?.refresh?.();
    if (saved.watch_enabled) await load();
  });

  const changeWatch = (action) => run(action, async () => {
    // A later submission must not be dismissed by a teacher reviewing an older list.
    const body = { class_id: classId, action };
    if (action === 'dismiss') body.version = detail.watch.version;
    let saved;
    try {
      saved = await googleJson(`${path}/watch`, 'PUT', body);
    } catch (e) {
      if (e.status === 409 && live.current) {
        await load();
        lulia?.refresh?.();
      }
      throw e;
    }
    if (!live.current) return;
    // A poll may have changed who is pending during an extension. Never pair a newer
    // review version with older rows. Stopping or dismissing needs no further file access.
    if (saved.watch?.pending) await load();
    else setDetail((d) => ({
      ...d, watch: saved.watch, papers: d.papers.map((row) => ({ ...row, new_submission: null, direct_submission: false })),
    }));
    if (action === 'dismiss') setNotice('Marked as reviewed. Grades stayed the same.');
    lulia?.refresh?.();
  });

  const choose = (fileIds) => run('choose', async () => {
    let picked;
    try {
      picked = await pickGoogleFiles(fileIds, isForm(detail) ? 'Select the Form, then press Select' : COPIES_HEADING);
    } catch (e) {
      const told = integrationError(e);
      if (live.current) setError({ code: told.code, message: e?.status ? told.message : 'Google’s chooser did not open. Try again.' });
      return;
    }
    if (!picked.length) return;
    const after = await load();
    lulia?.refresh?.();
    const left = filesToChoose(after.papers).filter((id) => fileIds.includes(id)).length;
    if (isForm(after)) {
      if (live.current && left) setError({ code: 'needs_file', message: 'Lulia still cannot open this Form. Use the Google account that has it, then choose it again.' });
      return;
    }
    if (live.current) setNotice(left ? `${left} ${left === 1 ? 'copy is' : 'copies are'} still to choose.` : 'Lulia can open the selected work.');
  });

  const grade = (list, onlyNew = false) => run(onlyNew ? 'gradeNew' : 'grade', async () => {
    stop.current = false;
    setResults({});
    setProgress({ done: 0, total: list.length });
    // A student can take a copy back between this page loading and the teacher pressing Grade.
    const body = onlyNew ? { class_id: classId, only_new: true } : { class_id: classId };
    const out = await gradeEach(list, {
      grade: (row) => googleJson(`${path}/papers/${encodeURIComponent(row.id)}/grade`, 'POST', body),
      readError: integrationError,
      stopped: () => stop.current,
      report: (id, result) => {
        if (!live.current) return;
        setResults((prev) => ({ ...prev, [id]: result }));
        if (result.state !== 'grading') setProgress((prev) => prev && { ...prev, done: prev.done + 1 });
      },
    });
    if (!live.current) return;
    setProgress(null);
    setNotice(gradedSummary(out));
    lulia?.refresh?.();
    await load();
    if (live.current) setResults(Object.fromEntries(Object.entries(out.results).filter(([, r]) => r.state === 'failed')));
  });

  // A response whose name did not say whose it is: the teacher says, and it is graded as that student's.
  const place = (responseId, row) => run(`place:${responseId}`, async () => {
    await googleJson(`${path}/papers/${encodeURIComponent(row.id)}/grade`, 'POST', { class_id: classId, response_id: responseId });
    if (live.current) setNotice(`Graded as ${row.name}'s.`);
    lulia?.refresh?.();
    await load();
  });

  const approve = () => run('approve', async () => {
    const r = await apiFetch('/api/v1/submissions/approve', { method: 'POST', body: JSON.stringify({ submission_ids: approvable(detail.papers) }) });
    setNotice(`${r.approved.length} ${r.approved.length === 1 ? 'paper' : 'papers'} approved.${r.skipped?.length ? ` ${r.skipped.length} still need you.` : ''}`);
    lulia?.refresh?.();
    await load();
  });

  const send = () => run('send', async () => {
    const r = await googleJson(`${path}/scores`, 'POST', { class_id: classId });
    setNotice(scoresSummary(r));
    setKept(r.kept || []);
    await load();
  });

  const back = (
    <button type="button" onClick={onBack} className="inline-flex items-center gap-1 text-[13px] mb-3" style={{ color: 'var(--text-mid)' }}>
      <ArrowLeft className="w-4 h-4" aria-hidden /> {backLabel}
    </button>
  );

  // The teacher's own slides: learn them once (or change the key), then grade like Lulia's.
  if (editingKey || (!detail && error?.code === 'setup_needed')) {
    return (
      <>
        {back}
        <OwnSlidesSetup path={path} classId={classId} onSaved={() => {
          setEditingKey(false); setError(null); setNotice('The key is saved.');
          load().catch((e) => { if (live.current) setError(integrationError(e)); });
        }} />
      </>
    );
  }

  // Writing in a Google Doc: feedback in place of a grade.
  if (!detail && error?.code === 'writing') {
    return (
      <WritingFeedback path={path} classId={classId} back={back} onProblem={(known) => {
        const needs = ['classroom_roster_required', 'drive_required'].includes(known.code);
        if (needs) setError(known);
        return needs;
      }} />
    );
  }

  if (!detail) {
    return (
      <>
        {back}
        {error?.code === 'classroom_roster_required' ? (
          <Connect label="Allow class lists" onPress={() => onAllow('classroom', { roster: true })}
            text="To put each student's work with the right student, Lulia has to see who is in your Classroom course. Google asks you once. Names are matched to your class list in Lulia and never go to an AI service." />
        ) : error?.code === 'drive_required' ? (
          <Connect product="drive" label="Connect Google Drive" onPress={() => onAllow('drive')}
            text="Connect Google Drive with the same Google account you use for Classroom, so Lulia can open the work you choose." />
        ) : error ? <Note tone="bad">{error.message}</Note> : (
          <p className="py-12 flex items-center justify-center gap-2 text-[14px]" style={{ color: 'var(--text-mid)' }}>
            <Loader2 className="w-5 h-5 animate-spin" aria-hidden /> Reading the class&apos;s work…
          </p>
        )}
      </>
    );
  }

  const papers = detail.papers;
  const form = isForm(detail);
  const files = filesToChoose(papers);
  const toGrade = gradable(papers);
  const pending = detail.watch?.pending || 0;
  const direct = form && detail.watch?.source === 'forms';
  const recent = newSubmissions(papers, detail);
  const grading = progress ? `Grading ${Math.min(progress.done + 1, progress.total)} of ${progress.total}…` : '';
  const ready = approvable(papers);
  const toSend = unsent(papers, detail.max_points);
  const unmatched = papers.filter((p) => !p.student_id && !['not_turned_in', 'blank', 'no_response'].includes(p.status)).length;
  return (
    <>
      {back}
      {form
        ? <QuizWatch data={detail} saving={busy === 'watch'} disabled={!!busy} onChange={changeClassWatch} />
        : <SlidesChecks data={detail} disabled={!!busy} onAccept={acceptSlides} />}
      <div className="p-5 mb-4" style={card}>
        <div className="flex flex-wrap items-start gap-3">
          <div className="flex-1 min-w-[240px]">
            <h2 className="font-serif text-[20px] leading-tight" style={heading}>{detail.title}</h2>
            <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>
              {detail.course}{detail.due ? ` · due ${day(detail.due)}` : ''} · <GoogleLink url={detail.url}>Open in Classroom</GoogleLink>
              {form && detail.form?.opened && <> · <GoogleLink url={detail.form.url}>Open the Form</GoogleLink></>}
            </p>
            <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>{workSummary(papers)}</p>
            {!form && notTurnedInLine(papers) && <p className="text-[12.5px] mt-1" style={{ color: 'var(--text-light)' }}>{notTurnedInLine(papers)}</p>}
          </div>
          <div className="flex flex-wrap gap-2">
            {detail.own && (
              <button type="button" className={second} style={secondStyle} disabled={!!busy} onClick={() => setEditingKey(true)}>
                <KeyRound className="w-4 h-4" aria-hidden /> The key
              </button>
            )}
            <button type="button" className={second} style={secondStyle} disabled={!!busy} onClick={reload}>
              <RefreshCw className={`w-4 h-4 ${busy === 'reload' ? 'animate-spin' : ''}`} aria-hidden /> Check again
            </button>
          </div>
        </div>

        {(detail.watch || (form && detail.watch_enabled && papers.some((p) => p.paper))) && (
          <WatchStatus watch={detail.watch} disabled={!!busy} onChange={changeWatch} quiz={form}
            consentRequired={detail.slides_consent_required} />
        )}
        {pending > 0 && (
          <section className="mt-4 rounded-xl px-3.5 py-3" style={{ background: 'rgba(78,140,150,0.12)' }}>
            <h3 className="font-bold text-[14px]" style={heading}>
              {submissionCount(pending, detail.watch)}
              {recent.resubmitted > 0 && <span className="font-normal"> · {recent.resubmitted} resubmitted</span>}
            </h3>
            <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>
              {direct && detail.watch.shared && 'This shared quiz may include responses from other classes. '}
              {direct && detail.form?.loose?.length > 0 && <>
                Match unplaced responses to students below.{' '}
                {recent.toGrade.length > 0 && 'You can grade matched responses now. '}
              </>}
              {detail.watch.direct > 0 && 'Copies marked “Answers filled in” have an answer for every question. Students may still be editing. '}
              {!direct && 'New work appears first below. '}
              Marking as reviewed clears these alerts without changing grades.
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              {recent.files.length > 0 && (
                <button type="button" disabled={!!busy} className={primary} onClick={() => choose(recent.files)}>
                  {busy === 'choose' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <GoogleIcon product="drive" size={18} onColor />}
                  Choose {form ? 'the Form' : recent.files.length === 1 ? 'the new copy' : `${recent.files.length} new copies`}
                </button>
              )}
              {recent.toGrade.length > 0 && (
                <button type="button" disabled={!!busy} className={primary} onClick={() => grade(recent.toGrade, true)}>
                  {busy === 'gradeNew' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <CheckCircle className="w-4 h-4" aria-hidden />}
                  {busy === 'gradeNew' && grading ? grading : `Grade ${submissionCount(recent.toGrade.length, detail.watch)}`}
                </button>
              )}
              {detail.watch.version && (
                <button type="button" disabled={!!busy} className={second} style={secondStyle} onClick={() => changeWatch('dismiss')}>
                  {busy === 'dismiss' && <Loader2 className="w-4 h-4 animate-spin" aria-hidden />}
                  Mark as reviewed
                </button>
              )}
            </div>
            {recent.files.length > 0 && (
              <p className="text-[12.5px] mt-2" style={{ color: 'var(--text-mid)' }}>
                Select {form ? 'the Form' : recent.files.length === 1 ? 'the copy' : 'the new copies'} in Google Drive to let Lulia open {recent.files.length === 1 ? 'it' : 'them'}. {chooserTip(recent.files.length)}
                {!form && <span className="block mt-1">{SLIDES_CHOOSER_NOTE}</span>}
              </p>
            )}
          </section>
        )}

        {files.length > (pending ? recent.files.length : 0) && (
          <div className="mt-4 rounded-xl px-3.5 py-3 flex flex-wrap items-center gap-3" style={{ background: 'var(--amber-bg)' }}>
            <p className="flex-1 min-w-[240px] text-[13px]" style={heading}>
              {form ? <><b>Lulia cannot open this Form.</b> Google lets Lulia read a Form&apos;s responses only for a Form Lulia made or you chose. The chooser opens on just this one: select it, then press Select.</>
                : <><b>Lulia cannot open {files.length === 1 ? 'one copy' : `${files.length} copies`} yet.</b> Google lets Lulia open a student&apos;s copy only after you choose it. The chooser opens on just these files: select them all, then press Select. {chooserTip(files.length)}</>}
              {!form && <span className="block mt-1">{SLIDES_CHOOSER_NOTE}</span>}
            </p>
            <button type="button" className={pending ? second : primary} style={pending ? secondStyle : undefined} disabled={!!busy} onClick={() => choose(files)}>
              {busy === 'choose' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <GoogleIcon product="drive" size={18} onColor={!pending} />}
              Choose {pending && files.length > 1 ? `all ${files.length} copies` : form ? 'the Form' : files.length === 1 ? 'the copy' : 'the copies'}
            </button>
          </div>
        )}

        <div className="mt-4 flex flex-wrap items-center gap-2">
          {toGrade.length > (pending ? recent.toGrade.length : 0) && (
            <button type="button" className={pending ? second : primary} style={pending ? secondStyle : undefined} disabled={!!busy} onClick={() => grade(toGrade)}>
              {busy === 'grade' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <CheckCircle className="w-4 h-4" aria-hidden />}
              {busy === 'grade' && grading ? grading : `Grade ${pending && toGrade.length > 1 ? 'all ' : ''}${toGrade.length} ${toGrade.length === 1 ? 'paper' : 'papers'}`}
            </button>
          )}
          {progress && <button type="button" className={second} style={secondStyle} onClick={() => { stop.current = true; }}>Stop</button>}
          {ready.length > 0 && (
            <button type="button" className={toGrade.length ? second : primary} style={toGrade.length ? secondStyle : undefined} disabled={!!busy} onClick={approve}>
              {busy === 'approve' && <Loader2 className="w-4 h-4 animate-spin" aria-hidden />} Approve the {ready.length} ready
            </button>
          )}
          {toSend.length > 0 && detail.from_lulia && detail.max_points && (
            <button type="button" className={second} style={secondStyle} disabled={!!busy} onClick={send}>
              {busy === 'send' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <GoogleIcon product="classroom" size={18} />}
              Send {toSend.length} approved {toSend.length === 1 ? 'score' : 'scores'} to Classroom
            </button>
          )}
        </div>
        {progress && <p className="text-[12px] mt-2" style={{ color: 'var(--text-light)' }}>Keep this page open. If you leave, the rest wait for you here.</p>}
        {toSend.length > 0 && !detail.max_points && (
          <p className="text-[12.5px] mt-2" style={{ color: 'var(--text-mid)' }}>To send scores to Classroom, give this assignment points there, then press Check again.</p>
        )}
        {toSend.length > 0 && detail.max_points && !detail.from_lulia && (
          <p className="text-[12.5px] mt-2" style={{ color: 'var(--text-mid)' }}>You posted this one yourself, so Google does not let Lulia send its scores. Type them in Classroom.</p>
        )}
      </div>

      {error?.code === 'classroom_write_required' ? (
        <div className="mb-3"><Connect label="Allow Classroom grades" onPress={() => onAllow('classroom', { write: true })} text="Google has to let Lulia manage your classwork before it can send scores. It asks you once." /></div>
      ) : error && <Note tone="bad">{error.message}</Note>}
      {notice && <Note tone="good">{notice}</Note>}
      {kept.length > 0 && (
        <Note>
          <b>Not sent:</b> {kept.map((k) => `${k.name}: ${k.why}`).join(' ')}
        </Note>
      )}
      {unmatched > 0 && (
        <Note>
          <AlertTriangle className="w-4 h-4 inline mr-1" style={{ color: 'var(--amber)' }} aria-hidden />
          {unmatched} {unmatched === 1 ? 'student does' : 'students do'} not match a name on your class list. Grade them anyway and say whose paper it is in Review, or{' '}
          <Link href={`/classes/${classId}?tab=students`} className="underline font-bold" style={{ color: 'var(--coral)' }}>fix the class list</Link> first.
        </Note>
      )}

      {form && <FormResponses form={detail.form} papers={papers} busy={busy} onPlace={place} />}

      <div className="overflow-x-auto" style={card}>
        <table className="w-full">
          <thead>
            <tr style={{ borderBottom: '1px solid var(--border)' }}>
              {['Student', 'Work', 'Score', ''].map((h, i) => (
                <th key={h || i} className="text-left px-4 py-3 text-[10px] uppercase tracking-wider font-bold" style={{ color: 'var(--text-light)' }}>{h || <span className="sr-only">Open</span>}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {recent.rows.map((row) => {
              const state = rowState(row, results[row.id], detail.kind);
              return (
                <tr key={row.id} style={{ borderBottom: '1px solid var(--border)' }}>
                  <td className="px-4 py-2.5 text-[13px] font-semibold" style={heading}>
                    {row.name}
                    {row.new_submission && <span className="ml-2 rounded-full px-2 py-0.5 text-[11px] font-bold" style={TONES.teal}>
                      {row.direct_submission ? 'Answers filled in' : row.new_submission === 'resubmitted' ? 'Resubmitted' : 'New'}
                    </span>}
                    {row.late && !row.direct_submission && <span className="ml-2 text-[11px] font-bold" style={{ color: 'var(--amber)' }}>{direct ? 'Late in Classroom' : 'Late'}</span>}
                    {!form && notTurnedInCopy(row) && <span className="ml-2 text-[11px] font-bold" style={{ color: 'var(--amber)' }}>Not turned in</span>}
                    {row.typed && <span className="block text-[12px] font-normal" style={{ color: 'var(--text-mid)' }}>Typed “{row.typed}” on the Form</span>}
                    {row.sent_times > 1 && !row.paper?.note && <span className="block text-[12px] font-normal" style={{ color: 'var(--text-mid)' }}>Sent {row.sent_times} times: Lulia grades the newest</span>}
                    {row.paper?.note && <span className="block text-[12px] font-normal" style={{ color: 'var(--text-mid)' }}>{row.paper.note}</span>}
                  </td>
                  <td className="px-4 py-2.5 text-[12px]">
                    <span className="inline-block rounded-full px-2 py-0.5 font-bold" style={TONES[state.tone]}>{state.text}</span>
                  </td>
                  <td className="px-4 py-2.5 text-[13px] whitespace-nowrap" style={heading}>
                    {row.paper ? <><b>{row.paper.earned}</b> / {row.paper.possible}</> : <span style={{ color: 'var(--text-light)' }}>–</span>}
                    {row.paper?.sent != null && <span className="block text-[11px]" style={{ color: 'var(--text-light)' }}>{row.paper.sent} in Classroom</span>}
                  </td>
                  <td className="px-4 py-2.5 text-[12.5px] text-right whitespace-nowrap">
                    {row.paper ? <Link href={`/grades/${row.paper.submission_id}`} className="font-bold underline" style={{ color: 'var(--coral)' }}>Review</Link>
                      : <GoogleLink url={row.url}>{form ? 'Open response' : 'Open copy'}</GoogleLink>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

function ClassroomGradingInner() {
  const params = useSearchParams();
  const router = useRouter();
  const { activeClassId } = useClassContext();
  const [providers, setProviders] = useState(null);
  const [error, setError] = useState(null);
  const [connecting, setConnecting] = useState(false);
  const courseId = params.get('course');
  const workId = params.get('work');
  const several = useMemo(() => readKeys(params.get('several')), [params]);
  const open = Boolean(courseId && workId) || several.length > 0;
  const toList = () => router.push('/grades/classroom');
  const toSeveral = (keys, replace = false) => {
    if (!keys.length) { toList(); return; }
    const url = `/grades/classroom?several=${encodeURIComponent(keys.join(','))}`;
    if (replace) router.replace(url); else router.push(url);
  };
  const toWork = (item, from = []) => router.push(`/grades/classroom?course=${encodeURIComponent(item.course_id)}&work=${encodeURIComponent(item.coursework_id)}${from.length ? `&several=${encodeURIComponent(from.join(','))}` : ''}`);

  useEffect(() => { loadGoogleProviders().then(setProviders); }, []);

  const classroom = providers?.classroom;
  const drive = providers?.drive;

  // Another class was picked: its assignments, never the ones the page was showing.
  const shown = useRef(activeClassId);
  useEffect(() => {
    if (shown.current && activeClassId && shown.current !== activeClassId && open) router.replace('/grades/classroom');
    shown.current = activeClassId;
  }, [activeClassId, open, router]);

  async function allow(provider, options = {}) {
    setConnecting(true);
    try { await connectAndReturn(provider, options); } catch (e) { setError(integrationError(e)); setConnecting(false); }
  }

  let body;
  if (!providers) body = <p className="py-12 text-center text-[14px]" style={{ color: 'var(--text-light)' }}>Loading…</p>;
  else if (!classroom?.enabled || !drive?.enabled) body = <Note>Grading from Google Classroom is not available here.</Note>;
  else if (!classroom.connected) body = <Connect label="Connect Google Classroom" busy={connecting} onPress={() => allow('classroom')} text="Connect Google Classroom to grade the slides and Google Forms quizzes your class did there." />;
  else if (!drive.connected) body = <Connect product="drive" label="Connect Google Drive" busy={connecting} onPress={() => allow('drive')} text="Connect Google Drive with the same Google account, so Lulia can open the slides and Forms you choose." />;
  else if (courseId && workId && activeClassId) {
    body = <Work key={`${activeClassId}.${courseId}.${workId}`} classId={activeClassId} courseId={courseId} workId={workId}
      onBack={several.length ? () => toSeveral(several) : toList} onAllow={allow}
      backLabel={several.length ? `The ${several.length} you chose` : undefined} />;
  } else if (several.length && activeClassId) {
    body = <GradeSeveral key={activeClassId} classId={activeClassId} keys={several} onBack={toList}
      onOpen={(item) => toWork(item, several)} onKeys={(keys) => toSeveral(keys, true)} onAllow={allow} />;
  } else if (error) body = <Note tone="bad">{error.message}</Note>;
  else if (!activeClassId) body = <Note>Choose a class to see its assignments.</Note>;
  else body = <WorkList key={activeClassId} classId={activeClassId} onOpen={(item) => toWork(item)} onGradeSeveral={(keys) => toSeveral(keys)} />;

  return (
    <div className="max-w-[1000px] mx-auto">
      <Link href="/grades" className="inline-flex items-center gap-1 text-[13px] mb-2" style={{ color: 'var(--text-mid)' }}>
        <ArrowLeft className="w-4 h-4" aria-hidden /> Grades
      </Link>
      <h1 className="flex items-center gap-2 font-serif text-[26px]" style={heading}><GoogleIcon product="classroom" size={32} /> Grade from Classroom</h1>
      <p className="text-[14px] mb-4" style={{ color: 'var(--text-mid)' }}>
        You can grade Slides and Google Forms quizzes even before students turn them in. You review and approve everything.
      </p>
      {body}
    </div>
  );
}

export default function ClassroomGradingPage() {
  return (
    <Suspense fallback={<div className="p-8 text-[13px]" style={{ color: 'var(--text-light)' }}>Loading…</div>}>
      <ClassroomGradingInner />
    </Suspense>
  );
}
