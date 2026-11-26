'use client';

import { useEffect, useReducer, useRef, useState } from 'react';
import Link from 'next/link';
import { MonitorUp, Square, X } from 'lucide-react';
import { useAuth } from '@/components/AuthContext';
import { makeReview, mergeFrame, readReportFrame, requiresReportConfirmation, supportedReports } from './reportEvidence.mjs';
import { cleanReading, frameFromReading } from './extensionReading.mjs';
import { NOTE_LIMIT, appendPlanningNote, planningNoteCapacity } from '@/lib/integrationHandoff.mjs';
import ReportSkillReview from './ReportSkillReview';
import ReportFileReview from './ReportFileReview';
import ReviewedExport from './ReviewedExport';
import { draftReducer, emptyDrafts, gradeForReview, growthForReview, hasDraftWork } from './reviewDrafts.mjs';
import { syntheticTokens } from './syntheticReports.mjs';
import { useLuliaForChrome } from './useLuliaForChrome';
import { useReportCapture } from './useReportCapture';

const EMPTY_PROVIDERS = [];
const EMPTY_MODES = {};
const BUTTON = 'inline-flex items-center justify-center gap-2 rounded-xl border border-[var(--border)] px-3 py-2 text-sm font-semibold hover:bg-[var(--warm-bg)] disabled:cursor-not-allowed disabled:opacity-50';
const PRIMARY = BUTTON + ' bg-[#bd553d] text-white border-transparent hover:bg-[#a84934]';
const FIELD = 'w-full rounded-xl border border-[var(--border)] bg-white px-3 py-2 text-sm text-[var(--text-dark)]';
const CARD = 'rounded-2xl border border-[var(--border)] p-4';
const DISCARD_DRAFTS = 'Discard the edited or verified drafts in this report? Copy or print anything you want to keep first.';
const MODES = [
  ['lessons', 'Suggest lessons'],
  ['growth', 'Draft growth plans'],
  ['grades', 'Draft grades'],
];

function evidenceLabel(cell) {
  if (cell.status !== 'observed') return cell.status === 'conflict' ? 'Conflicting readings' : 'Unreadable or unscored';
  if (cell.type === 'proficiency') return cell.value;
  if (cell.type === 'smartscore') return 'SmartScore ' + cell.value;
  if (cell.type === 'percent') return cell.value + '%';
  return cell.value + ' / ' + cell.maximum;
}

function covers(context) {
  if (context.identityLabels?.length) {
    const labels = context.identityLabels.map(({ label, value }) => label + ': ' + value);
    if (context.title && !context.identityLabels.some((field) => field.value === context.title)) labels.unshift(context.title);
    return labels.join(' · ');
  }
  const details = [context.title, context.classLabel, context.period].filter(Boolean);
  return details.length ? details.join(' · ') : 'Assignment or date details were not visible.';
}

export function ShareReportPanel({
  classId,
  className,
  planningNote = '',
  onClose,
  onAddToNextWeek,
  onStageForNextWeek,
  onUseBrowserEvidence,
  approvedProviders = EMPTY_PROVIDERS,
  approvedReportModes = EMPTY_MODES,
  approvedSurfaces = EMPTY_PROVIDERS,
  extensionIds = EMPTY_PROVIDERS,
  allowSynthetic = false,
}) {
  const { teacher } = useAuth();
  const dialog = useRef(null);
  const evidenceRef = useRef(null);
  const allowed = Object.keys(supportedReports).filter((id) => approvedProviders.includes(id) && approvedReportModes[id]?.length);
  const [provider, setProvider] = useState('');
  const [pending, setPending] = useState(null);
  const [evidence, setEvidence] = useState(null);
  const [mode, setMode] = useState('lessons');
  const [notice, setNotice] = useState('');
  const [instructionalTarget, setInstructionalTarget] = useState('80');
  const [gradeTarget, setGradeTarget] = useState('80');
  const [classSizeInput, setClassSizeInput] = useState('');
  const [classSize, setClassSize] = useState(null);
  const [skillMappings, setSkillMappings] = useState({});
  const [points, setPoints] = useState('10');
  const [grading, setGrading] = useState('goal');
  const [drafts, dispatch] = useReducer(draftReducer, emptyDrafts);
  const synthetic = evidence?.sample === true || (!evidence && pending?.sample === true);
  const [selectedLessons, setSelectedLessons] = useState(null);
  const [shortForm, setShortForm] = useState(false);
  const [confirmedLesson, setConfirmedLesson] = useState(null);
  const { phase, error, start, stop, read, canForward, forwardWheel, attachPreview } = useReportCapture(classId, approvedSurfaces);

  const live = phase === 'preview' || phase === 'reading';
  const activeProvider = allowed.includes(provider) ? provider : allowed[0] || '';

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal();
  }, []);

  const hasEditedDrafts = hasDraftWork(drafts);
  useEffect(() => {
    if (!hasEditedDrafts) return;
    function confirmLeaving(event) {
      event.preventDefault();
      event.returnValue = '';
    }
    function confirmHistoryChange(event) {
      if (event.navigationType === 'traverse' && event.destination.sameDocument && event.cancelable
        && !window.confirm(DISCARD_DRAFTS)) event.preventDefault();
    }
    window.addEventListener('beforeunload', confirmLeaving);
    window.navigation?.addEventListener('navigate', confirmHistoryChange);
    return () => {
      window.removeEventListener('beforeunload', confirmLeaving);
      window.navigation?.removeEventListener('navigate', confirmHistoryChange);
    };
  }, [hasEditedDrafts]);

  // The callers key this dialog by authenticated teacher and class.
  function clearDecisions() {
    dispatch({ type: 'reset' });
    setClassSize(null);
    setClassSizeInput('');
    setSkillMappings({});
    setConfirmedLesson(null);
    setShortForm(false);
    setSelectedLessons(null);
  }

  function resetReview() {
    evidenceRef.current = null;
    setEvidence(null);
    setPending(null);
    setNotice('');
    clearDecisions();
  }

  function mayDiscard() {
    return !hasEditedDrafts || window.confirm(DISCARD_DRAFTS);
  }

  function chooseProvider(id) {
    if (!mayDiscard()) return;
    stop();
    resetReview();
    setProvider(id);
    setMode('lessons');
    setGrading(id === 'ixl' ? 'goal' : 'proportional');
  }

  function handleShare() {
    if (!allowed.includes(activeProvider) || !mayDiscard()) return;
    resetReview();
    setGrading(activeProvider === 'ixl' ? 'goal' : 'proportional');
    void start();
  }

  function handleSample(id) {
    if (!mayDiscard()) return;
    stop();
    resetReview();
    setProvider(id);
    setGrading(id === 'ixl' ? 'goal' : 'proportional');
    setPending({ ...readReportFrame(id, syntheticTokens(id)), sample: true });
  }

  function acceptContext() {
    if (!pending || !mayDiscard()) return;
    const next = mergeFrame(null, pending);
    evidenceRef.current = next;
    setEvidence(next);
    setPending(null);
    clearDecisions();
    setClassSizeInput(pending.context.classTotal == null ? '' : String(pending.context.classTotal));
    setNotice('');
    if (live) handleRead();
  }

  function handleRead() {
    void read((tokens, viewportKey) => {
      const current = evidenceRef.current;
      const detected = readReportFrame(activeProvider, tokens, current?.context);
      if (!detected) {
        setNotice('The report or its column labels were not readable. Open a supported report and keep its headers visible.');
        return !current;
      }
      const frame = { ...detected, viewportKey };
      if (requiresReportConfirmation(current, frame)) {
        setPending(frame);
        return false;
      }
      const next = mergeFrame(current, frame);
      setNotice('');
      evidenceRef.current = next;
      setEvidence(next);
      return true;
    });
  }

  // A reading from Lulia for Chrome goes through the same reader and the same
  // confirmation as a shared tab. It never leaves this browser.
  function receiveReading(raw) {
    const reading = cleanReading(raw);
    if (!reading) {
      setNotice('Lulia for Chrome sent a page Lulia could not read. Click it again on the report tab.');
      return;
    }
    const name = supportedReports[reading.provider].name;
    if (!allowed.includes(reading.provider)) {
      setNotice(name + ' reports are not turned on for this account yet.');
      return;
    }
    const current = reading.provider === activeProvider ? evidenceRef.current : null;
    const frame = frameFromReading(reading);
    if (!frame) {
      setNotice('That page is not a ' + name + ' report Lulia knows. Open ' + (reading.provider === 'ixl' ? 'the Score Grid' : 'a supported report') + ' and click Lulia for Chrome again.');
      return;
    }
    if (current && !requiresReportConfirmation(current, frame)) {
      const next = mergeFrame(current, frame);
      evidenceRef.current = next;
      setEvidence(next);
      setNotice('');
      return;
    }
    if (current) {
      stop();
      setPending(frame);
      setNotice('');
      return;
    }
    if (!mayDiscard()) return;
    stop();
    resetReview();
    setProvider(reading.provider);
    setMode('lessons');
    setGrading(reading.provider === 'ixl' ? 'goal' : 'proportional');
    setPending(frame);
    setNotice('');
  }
  const extensionReady = useLuliaForChrome(extensionIds, receiveReading, classId, teacher?.teacher_id);

  function handleClose() {
    stop();
    resetReview();
    onClose?.();
  }

  const validTarget = (value) => value !== '' && Number.isFinite(Number(value)) && Number(value) >= 0 && Number(value) <= 100;
  const boundsOkay = (grading !== 'goal' || validTarget(gradeTarget)) && points !== '' && Number(points) > 0 && Number(points) <= 1000;
  const review = makeReview(evidence, { target: Number(instructionalTarget), gradeTarget: Number(gradeTarget), points: Number(points), mode: grading, classSize, skillMappings });
  const grades = review.grades.map((row) => gradeForReview(row, drafts, boundsOkay ? Number(points) : NaN));
  const growth = validTarget(instructionalTarget) ? review.growth.map((row) => growthForReview(row, drafts)) : [];
  const enabledModes = MODES.filter(([id]) => synthetic || approvedReportModes[evidence?.context.provider]?.includes(id));
  const activeMode = enabledModes.some(([id]) => id === mode) ? mode : enabledModes[0]?.[0];
  const suggestions = validTarget(instructionalTarget) ? review.suggestions : [];
  const selected = suggestions.filter((entry, index) => selectedLessons === null ? index === 0 : selectedLessons.includes(entry.id));
  const summary = selected.map((entry) => (shortForm && entry.shortNote) || entry.note).join('\n\n');
  const checkedLesson = Boolean(summary && confirmedLesson?.evidence === evidence && confirmedLesson.summary === summary
    && confirmedLesson.target === instructionalTarget && confirmedLesson.classSize === classSize);
  const room = planningNoteCapacity(planningNote);
  const fits = Boolean(summary && appendPlanningNote(planningNote, summary) !== null);

  function changeGradeSetting(setter, value) {
    setter(value);
    dispatch({ type: 'recalculateGrades' });
    setNotice('Draft points were recalculated. Review any grade corrections and verify the new values.');
  }

  function useSuggestion() {
    if (synthetic || live || pending || !checkedLesson || summary.length > NOTE_LIMIT || !mayDiscard()) return;
    const transfer = fits ? onAddToNextWeek : onStageForNextWeek;
    if (transfer?.(summary) !== true) {
      setNotice('The suggestion is still here. Check your Next Week note and any pending suggestion, then try again.');
      return;
    }
    dialog.current?.close();
  }

  return (
    <dialog
      ref={dialog}
      aria-label="Share a Report"
      className="w-11/12 max-w-4xl max-h-[92dvh] overflow-y-auto rounded-2xl bg-[var(--warm-card)] p-0 text-[var(--text-dark)] shadow-2xl backdrop:bg-black/40"
      onClose={handleClose}
      onCancel={(event) => { event.preventDefault(); if (mayDiscard()) dialog.current?.close(); }}
    >
      <header className="flex items-start justify-between gap-4 border-b border-[var(--border)] px-5 py-4">
        <div>
          <h2 className="font-serif text-2xl">Share a Report</h2>
          <p className="mt-1 text-sm text-[var(--text-mid)]">Review class results from a tab or window you choose to share.</p>
        </div>
        <button type="button" className={BUTTON} aria-label="Close report review" onClick={() => { if (mayDiscard()) dialog.current?.close(); }}><X size={17} /></button>
      </header>
      <div className="space-y-4 p-5">
        {onUseBrowserEvidence && allowed.includes('ixl') && approvedReportModes.ixl.includes('growth') &&
          !live && !pending && !evidence && phase !== 'requesting' &&
          <Link className="block text-sm font-semibold underline" href="/dashboard/growth-reports">
            Build a class growth plan from an IXL Score Grid and optional MAP scores
          </Link>}
        {onUseBrowserEvidence && (
          <ReportFileReview classId={classId} className={className}
            allowedProviders={allowed.filter(id => approvedReportModes[id].includes('lessons'))}
            onUseBrowserEvidence={onUseBrowserEvidence} />
        )}
        <section className={CARD} aria-label="Choose a teaching tool">
          <p className="mb-3 text-sm text-[var(--text-mid)]">Lulia reads the visible report on this device. Stop sharing here or in your browser. Closing this review discards its student rows and drafts. You choose whether to look up a reviewed curriculum label, copy or print reviewed drafts, or send a class-level suggestion to Next Week.</p>
          {allowed.length ? (
            <>
              <div className="flex flex-wrap items-end gap-3">
                <label className="min-w-44 flex-1 text-sm font-semibold">
                  Teaching tool
                  <select className={FIELD + ' mt-1'} value={activeProvider} onChange={(event) => chooseProvider(event.target.value)} disabled={live || phase === 'requesting'}>
                    {allowed.map((id) => <option key={id} value={id}>{supportedReports[id].name}</option>)}
                  </select>
                </label>
                {!live ? (
                  <button type="button" className={PRIMARY} onClick={handleShare} disabled={phase === 'requesting'}>
                    <MonitorUp size={16} /> {phase === 'requesting' ? 'Waiting for the browser…' : 'Share a tab or window'}
                  </button>
                ) : (
                  <button type="button" className={BUTTON} onClick={() => stop()}>
                    <Square size={15} /> Stop sharing
                  </button>
                )}
              </div>
              {supportedReports[activeProvider] && (
                <p className="mt-2 text-xs text-[var(--text-mid)]">
                  Supported reports include {supportedReports[activeProvider].reports.map((report) => report[1]).join(', ')}. Pick only the report tab or its own window.
                  {activeProvider === 'ixl' && !extensionReady && ' If student column labels are rotated in the Score Grid, use the Skill Score Chart for a class review.'}
                </p>
              )}
              {extensionReady && (
                <p className="mt-2 text-xs text-[var(--text-mid)]" role="status">
                  Lulia for Chrome is connected. Open its side panel for browser tasks and class export review.
                </p>
              )}
            </>
          ) : (
            <p className="text-sm">Live report sharing is currently unavailable for this account.</p>
          )}
          {allowSynthetic && !live && (
            <div className="mt-3 flex flex-wrap gap-2 border-t border-[var(--border)] pt-3">
              {Object.entries(supportedReports).map(([id, item]) => (
                <button className={BUTTON} type="button" key={id} onClick={() => handleSample(id)}>Try a {item.name} sample</button>
              ))}
            </div>
          )}
        </section>
        {error && <p role="status" className="rounded-xl bg-[#f9ece5] px-3 py-2 text-sm">{error}</p>}
        {notice && <p role="status" className="rounded-xl bg-[#fbf1dc] px-3 py-2 text-sm">{notice}</p>}

        {live && (
          <section className={CARD}>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <span role="status" className="text-sm font-semibold">{phase === 'reading' ? 'Reading the visible report' : 'Sharing is active'}</span>
              <div className="flex flex-wrap gap-2">
                {canForward && <button type="button" className={BUTTON} onClick={() => void forwardWheel()}>Scroll in preview</button>}
                {phase === 'preview' && !pending && (
                  <button type="button" className={PRIMARY} onClick={handleRead}>{evidence ? 'Continue reading' : 'Read visible report'}</button>
                )}
              </div>
            </div>
            <video autoPlay muted playsInline ref={attachPreview} aria-label="Preview of the shared report" className="max-h-[42vh] w-full rounded-xl border border-[var(--border)] bg-[#332b26] object-contain" />
            <p className="mt-2 text-xs text-[var(--text-mid)]">When you scroll a student list, keep two of the previous rows visible and pause briefly. The report video and student details stay on this device.</p>
          </section>
        )}

        {pending && (
          <section className={CARD} aria-label="Confirm report context">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="font-semibold">{pending.context.source} {pending.context.name}</h3>
                <p className="text-sm text-[var(--text-mid)]">{covers(pending.context)}</p>
                <p className="mt-1 text-sm">Check the class, dates and report filters in the source before using this view for {pending.sample ? 'the fictional sample class' : className || 'the selected class'}.</p>
                {pending.warnings?.map(message => <p key={message} className="mt-1 text-sm">{message}</p>)}
                {!!pending.unreadable && <p className="mt-1 text-sm">{pending.unreadable} unreadable row(s) omitted.</p>}
                {evidence && <>
                  <p className="mt-2 text-sm"><strong>Previous view</strong> · {covers(evidence.context)}</p>
                  <p className="mt-1 text-sm">The report changed or its filters could not be verified. Confirming starts a new review with the newly detected view.</p>
                </>}
              </div>
              <div className="flex flex-wrap gap-2">
                {evidence && <button type="button" className={BUTTON} onClick={() => { stop(); setPending(null); }}>Keep previous review</button>}
                <button type="button" className={PRIMARY} onClick={acceptContext}>Confirm report</button>
              </div>
            </div>
          </section>
        )}

        {evidence && (
          <section className={CARD} aria-label="Review suggested outputs">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h3 className="font-serif text-xl">{synthetic ? 'Sample review' : 'Report review'}</h3>
                <p className="mt-1 text-xs text-[var(--text-mid)]">
                  {evidence.context.source} {evidence.context.name} · {covers(evidence.context)}
                </p>
              </div>
              <button type="button" className={BUTTON} onClick={() => { if (mayDiscard()) { stop(); resetReview(); } }}>Discard review</button>
            </div>
            <p className="mt-2 text-sm" role="status">
              {evidence.rows.length} student rows read · {review.classTotal == null ? 'class size unknown' : review.classTotal + ' students in report'}
              {evidence.unreadable ? ' · ' + evidence.unreadable + ' unreadable row(s) omitted' : ''}
              {evidence.rows.some((row) => row.ambiguous) ? ' · duplicate names need review' : ''}
            </p>
            {evidence.warnings?.map(message => <p key={message} className="mt-1 text-sm">{message}</p>)}
            {live && <p className="mt-2 text-xs text-[var(--text-mid)]">Stop sharing to verify the results and take a reviewed draft with you.</p>}
            <div className="my-4 flex flex-wrap gap-2">
              {enabledModes.map(([id, label]) => (
                <button type="button" className={activeMode === id ? PRIMARY : BUTTON} aria-pressed={activeMode === id} key={id} onClick={() => setMode(id)}>{label}</button>
              ))}
            </div>
            {(activeMode === 'lessons' || activeMode === 'growth') && (
              <div className="mb-4 space-y-3">
                <ReportSkillReview classId={classId} evidence={evidence} mappings={skillMappings} onChange={setSkillMappings} />
                <label className="block max-w-sm text-sm font-semibold">Instructional target (0–100)
                  <input className={FIELD + ' mt-1'} type="number" min="0" max="100" value={instructionalTarget} onChange={(event) => setInstructionalTarget(event.target.value)} />
                </label>
                <p className="text-xs text-[var(--text-mid)]">Compare SmartScores to this target in SmartScore units. Percentages and points use percent correct. Diagnostic proficiency uses the report’s own categories.</p>
              </div>
            )}
            {activeMode === 'lessons' && (
              <div className="space-y-3">
                <div className="flex flex-wrap items-end gap-2">
                  <label className="block max-w-sm text-sm font-semibold">Full class enrollment
                    <input className={FIELD + ' mt-1'} type="number" min="1" step="1" value={classSizeInput} onChange={(event) => { setClassSizeInput(event.target.value); setClassSize(null); }} />
                  </label>
                  <button type="button" className={BUTTON} disabled={!Number.isSafeInteger(Number(classSizeInput)) || Number(classSizeInput) < 1 || classSize === Number(classSizeInput)}
                    onClick={() => setClassSize(Number(classSizeInput))}>{classSize ? 'Class size confirmed' : 'Confirm class size'}</button>
                </div>
                <p className="text-xs text-[var(--text-mid)]">Check enrollment against your roster. A whole-class lesson needs at least five observed learners, two-thirds coverage and one-third of the enrolled class below target.</p>
                {classSize && evidence.context.classTotal != null && evidence.context.classTotal !== classSize && <p role="status" className="text-sm">The report shows {evidence.context.classTotal} students. Check the roster and report filters before using a whole-class suggestion.</p>}
                {suggestions.length > 0 ? (
                  <fieldset className="space-y-2">
                    <legend className="mb-2 font-semibold">Choose suggestions for Next Week</legend>
                    {suggestions.map((entry) => (
                      <label key={entry.id} className="flex items-start gap-2 rounded-xl border border-[var(--border)] p-3 text-sm">
                        <input type="checkbox" className="mt-1" checked={selected.some((item) => item.id === entry.id)}
                          onChange={(event) => setSelectedLessons([...selected.filter((item) => item.id !== entry.id).map((item) => item.id), ...(event.target.checked ? [entry.id] : [])])} />
                        <span><strong>{entry.label}</strong><br />Source: {entry.sourceHeading} · {entry.metric}<br />{entry.below} below target · {entry.observed} observed · {entry.classSize} enrolled</span>
                      </label>
                    ))}
                  </fieldset>
                ) : <p className="text-sm">No whole-class suggestion meets the evidence and coverage requirements yet.</p>}
                {validTarget(instructionalTarget) && review.targeted?.length > 0 && <div><h4 className="text-sm font-semibold">Targeted support</h4>
                  <ul className="mt-1 list-disc pl-5 text-sm">{review.targeted.map((entry) => <li key={entry.id ?? entry.skill + entry.metric}>{entry.text}</li>)}</ul></div>}
                {summary && (
                  <>
                    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={shortForm} onChange={(event) => setShortForm(event.target.checked)} />Use shorter suggestions</label>
                    <pre className="whitespace-pre-wrap rounded-xl bg-[var(--warm-bg)] p-3 font-sans text-sm" aria-label="Class-level planning note">{summary}</pre>
                    <p className="text-xs">{summary.length} characters selected · {room} available for a new paragraph in Next Week.</p>
                    {!fits && <p role="status" className="text-sm">Select fewer suggestions or use the shorter wording. You can take up to {NOTE_LIMIT} characters to Next Week for editing alongside your current note.</p>}
                    <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={checkedLesson} disabled={live || !!pending}
                      onChange={(event) => setConfirmedLesson(event.target.checked ? { evidence, summary, target: instructionalTarget, classSize } : null)} />I checked the source skill, scores, learner counts and class coverage against the report.</label>
                    {!synthetic && (fits ? onAddToNextWeek : onStageForNextWeek) && (
                      <button className={PRIMARY} type="button" disabled={!checkedLesson || summary.length > NOTE_LIMIT || live || !!pending} onClick={useSuggestion}>
                        {fits ? 'Add to Next Week' : 'Review in Next Week'}
                      </button>
                    )}
                    {synthetic && <p className="text-xs text-[var(--text-mid)]">Fictional samples stay out of Next Week.</p>}
                  </>
                )}
              </div>
            )}
            {activeMode === 'growth' && (
              <div className="space-y-3">
                {growth.length ? growth.map((row) => (
                  <div key={row.key} className="rounded-xl border border-[var(--border)] p-3">
                    <label><span className="block text-sm font-semibold">{row.label} · {row.skillLabel}</span>
                    <span className="mb-2 block text-xs text-[var(--text-mid)]">{evidenceLabel(row.evidence)} · Instructional target {row.metric}</span>
                    <textarea className={FIELD} rows={2} value={row.text}
                      onChange={(event) => dispatch({ type: 'editGrowth', key: row.key, value: event.target.value })} /></label>
                    <label className="mt-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={row.reviewed} disabled={live || !!pending || !row.eligible}
                      onChange={(event) => dispatch({ type: 'verifyGrowth', key: row.key, value: event.target.checked ? row.signature : null })} />Reviewed plan for {row.label}</label>
                  </div>
                )) : (
                  <p className="text-sm text-[var(--text-mid)]">No growth plans yet. Show student-level skill results to draft targeted practice.</p>
                )}
                <ReviewedExport key="growth" mode="growth" rows={growth} live={live || !!pending} />
              </div>
            )}
            {activeMode === 'grades' && (
              <div className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-3">
                  <label className="text-xs font-semibold">Grading method
                    <select className={FIELD + ' mt-1'} value={grading} onChange={(event) => changeGradeSetting(setGrading, event.target.value)}>
                      <option value="goal">Full credit at target</option>
                      <option value="proportional">Proportional credit</option>
                    </select>
                  </label>
                  {grading === 'goal' && <label className="text-xs font-semibold">Grading target (% or SmartScore on a 0–100 scale)
                    <input className={FIELD + ' mt-1'} type="number" min="0" max="100" value={gradeTarget} onChange={(event) => changeGradeSetting(setGradeTarget, event.target.value)} />
                  </label>}
                  <label className="text-xs font-semibold">Points possible
                    <input className={FIELD + ' mt-1'} type="number" min="1" max="1000" value={points} onChange={(event) => changeGradeSetting(setPoints, event.target.value)} />
                  </label>
                </div>
                {review.grades.length ? (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[34rem] text-left text-sm">
                      <thead className="border-b border-[var(--border)] text-xs"><tr><th scope="col" className="p-2">Student</th>
                        <th scope="col" className="p-2">Observed evidence</th><th scope="col" className="p-2">Draft points</th><th scope="col" className="p-2">Verified</th></tr></thead>
                      <tbody>{grades.map((grade) => {
                        const eligible = boundsOkay && grade.status === 'observed' && Number.isFinite(grade.draft);
                        return (
                          <tr className="border-b border-[var(--border)] align-top" key={grade.id}>
                            <td className="p-2">{grade.label}</td>
                            <td className="p-2">{grade.heading}<br /><span className="text-xs text-[var(--text-mid)]">{grade.status === 'ambiguous' ? 'Duplicate name' : evidenceLabel(grade)}</span></td>
                            <td className="p-2">
                              {eligible ? <input aria-label={'Draft points for ' + grade.label + ', ' + grade.heading}
                                type="number" min="0" max={points} step="0.01" className={FIELD + ' max-w-24'} value={grade.points}
                                onChange={(event) => dispatch({ type: 'editGrade', key: grade.id, value: event.target.value })} /> : <span className="text-xs">Pending</span>}
                            </td>
                            <td className="p-2"><input type="checkbox" disabled={live || !!pending || !grade.eligible} checked={grade.reviewed}
                              aria-label={'Verify student and score for ' + grade.label + ', ' + grade.heading}
                              onChange={(event) => dispatch({ type: 'verifyGrade', key: grade.id, value: event.target.checked ? grade.signature : null })} /></td>
                          </tr>
                        );
                      })}</tbody>
                    </table>
                  </div>
                ) : <p className="text-sm text-[var(--text-mid)]">Share a scored activity with student-level results to see a draft.</p>}
                <p className="text-xs text-[var(--text-mid)]">{grades.filter((row) => row.reviewed).length} verified · Drafts stay in this review session.</p>
                <ReviewedExport key="grades" mode="grades" rows={grades} live={live || !!pending} />
              </div>
            )}
          </section>
        )}
      </div>
    </dialog>
  );
}

export default ShareReportPanel;
