'use client';

import { useEffect, useRef, useState } from 'react';
import { MonitorUp, Square, X } from 'lucide-react';
import { catalog, makeReview, mergeFrame, readReportFrame, supportedReports } from './reportEvidence.mjs';
import { syntheticTokens } from './syntheticReports.mjs';
import { useReportCapture } from './useReportCapture';

const EMPTY_PROVIDERS = [];
const EMPTY_MODES = {};
const BUTTON = 'inline-flex items-center justify-center gap-2 rounded-xl border border-[var(--border)] px-3 py-2 text-sm font-semibold hover:bg-[var(--warm-bg)] disabled:cursor-not-allowed disabled:opacity-50';
const PRIMARY = BUTTON + ' bg-[#bd553d] text-white border-transparent hover:bg-[#a84934]';
const FIELD = 'w-full rounded-xl border border-[var(--border)] bg-white px-3 py-2 text-sm text-[var(--text-dark)]';
const CARD = 'rounded-2xl border border-[var(--border)] p-4';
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
  const details = [context.title, context.classLabel, context.period].filter(Boolean);
  return details.length ? details.join(' · ') : 'Assignment or date details were not visible.';
}

export function ShareReportPanel({
  classId,
  onClose,
  onAddToNextWeek,
  approvedProviders = EMPTY_PROVIDERS,
  approvedReportModes = EMPTY_MODES,
  approvedSurfaces = EMPTY_PROVIDERS,
  allowSynthetic = false,
}) {
  const dialog = useRef(null);
  const evidenceRef = useRef(null);
  const allowed = Object.keys(supportedReports).filter((id) => approvedProviders.includes(id) && approvedReportModes[id]?.length);
  const [provider, setProvider] = useState('');
  const [pending, setPending] = useState(null);
  const [evidence, setEvidence] = useState(null);
  const [mode, setMode] = useState('lessons');
  const [notice, setNotice] = useState('');
  const [target, setTarget] = useState('80');
  const [points, setPoints] = useState('10');
  const [grading, setGrading] = useState('goal');
  const [edits, setEdits] = useState({});
  const [verified, setVerified] = useState({});
  const [synthetic, setSynthetic] = useState(false);
  const [suggestionSkill, setSuggestionSkill] = useState('');
  const { phase, error, start, stop, read, canForward, forwardWheel, attachPreview } = useReportCapture(classId, approvedSurfaces);

  const live = phase === 'preview' || phase === 'reading';
  const activeProvider = allowed.includes(provider) ? provider : allowed[0] || '';

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal();
  }, []);

  useEffect(() => {
    evidenceRef.current = null;
    setEvidence(null);
    setPending(null);
    setNotice('');
    setEdits({});
    setVerified({});
    setSynthetic(false);
    setSuggestionSkill('');
  }, [classId]);

  function resetReview() {
    evidenceRef.current = null;
    setEvidence(null);
    setPending(null);
    setNotice('');
    setEdits({});
    setVerified({});
    setSynthetic(false);
    setSuggestionSkill('');
  }

  function chooseProvider(id) {
    stop();
    resetReview();
    setProvider(id);
    setMode('lessons');
    setGrading(id === 'ixl' ? 'goal' : 'proportional');
  }

  function handleShare() {
    if (!allowed.includes(activeProvider)) return;
    resetReview();
    setGrading(activeProvider === 'ixl' ? 'goal' : 'proportional');
    void start();
  }

  function handleSample(id) {
    stop();
    resetReview();
    setProvider(id);
    setSynthetic(true);
    setGrading(id === 'ixl' ? 'goal' : 'proportional');
    setPending(readReportFrame(id, syntheticTokens(id)));
  }

  function acceptContext() {
    if (!pending) return;
    const next = mergeFrame(null, pending);
    evidenceRef.current = next;
    setEvidence(next);
    setPending(null);
    setEdits({});
    setVerified({});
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
      if (!current || current.context.key !== frame.context.key) {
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

  function handleClose() {
    stop();
    resetReview();
    onClose?.();
  }

  const boundsOkay = target !== '' && points !== '' && Number(target) >= 0 && Number(target) <= 100 && Number(points) > 0 && Number(points) <= 1000;
  const review = makeReview(evidence, { target: Number(target) || 0, points: Number(points) || 0, mode: grading });
  const readyCount = review.grades.filter((grade) => verified[grade.id] && grade.draft != null && boundsOkay).length;
  const enabledModes = MODES.filter(([id]) => synthetic || approvedReportModes[evidence?.context.provider]?.includes(id));
  const activeMode = enabledModes.some(([id]) => id === mode) ? mode : enabledModes[0]?.[0];
  const summary = review.suggestions.find((suggestion) => suggestion.skill === suggestionSkill)?.note ?? review.summary;

  function useSuggestion() {
    if (onAddToNextWeek?.(summary) === false) {
      setNotice('This suggestion could not be added to Next Week. Check the current planner note and try again.');
      return;
    }
    handleClose();
  }

  return (
    <dialog
      ref={dialog}
      aria-label="Share a Report"
      className="w-11/12 max-w-4xl max-h-[92dvh] overflow-y-auto rounded-2xl bg-[var(--warm-card)] p-0 text-[var(--text-dark)] shadow-2xl backdrop:bg-black/40"
      onCancel={(event) => { event.preventDefault(); handleClose(); }}
    >
      <header className="flex items-start justify-between gap-4 border-b border-[var(--border)] px-5 py-4">
        <div>
          <h2 className="font-serif text-2xl">Share a Report</h2>
          <p className="mt-1 text-sm text-[var(--text-mid)]">Review class results from a tab or window you choose to share.</p>
        </div>
        <button type="button" className={BUTTON} onClick={handleClose} aria-label="Close report review"><X size={17} /></button>
      </header>
      <div className="space-y-4 p-5">
        <section className={CARD} aria-label="Choose a teaching tool">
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
                  {activeProvider === 'ixl' && ' If student column labels are rotated in the Score Grid, use the Skill Score Chart for a class review.'}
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
                {evidence && <p className="mt-1 text-sm">The report changed. Using this report replaces the current review.</p>}
              </div>
              <button type="button" className={PRIMARY} onClick={acceptContext}>Confirm report</button>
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
              <button type="button" className={BUTTON} onClick={() => { stop(); resetReview(); }}>Discard review</button>
            </div>
            <p className="mt-2 text-sm" role="status">
              {evidence.rows.length} student rows read · {review.classTotal == null ? 'class size unknown' : review.classTotal + ' students in report'}
              {evidence.unreadable ? ' · some rows were unreadable' : ''}
              {evidence.rows.some((row) => row.ambiguous) ? ' · duplicate names need review' : ''}
            </p>
            <div className="my-4 flex flex-wrap gap-2">
              {enabledModes.map(([id, label]) => (
                <button type="button" className={activeMode === id ? PRIMARY : BUTTON} aria-pressed={activeMode === id} key={id} onClick={() => setMode(id)}>{label}</button>
              ))}
            </div>
            {activeMode === 'lessons' && (
              <div>
                {summary ? (
                  <>
                    {review.suggestions.length > 1 && (
                      <label className="mb-3 block max-w-sm text-xs font-semibold">Choose lesson suggestions
                        <select className={FIELD + ' mt-1'} value={suggestionSkill} onChange={(event) => setSuggestionSkill(event.target.value)}>
                          <option value="">Top suggestions</option>
                          {review.suggestions.map(({ skill, label }) => <option value={skill} key={skill}>{label}</option>)}
                        </select>
                      </label>
                    )}
                    <p className="text-sm leading-6">{summary}</p>
                    {onAddToNextWeek && !synthetic && (
                      <button className={PRIMARY + ' mt-3'} type="button" onClick={useSuggestion}>Add to Next Week</button>
                    )}
                  </>
                ) : (
                  <p className="text-sm text-[var(--text-mid)]">No class recommendation yet. Share a supported skill report with enough readable evidence.</p>
                )}
              </div>
            )}
            {activeMode === 'growth' && (
              <div className="space-y-3">
                {review.growth.length ? review.growth.map((row) => (
                  <label key={row.id} className="block rounded-xl border border-[var(--border)] p-3">
                    <span className="block text-sm font-semibold">{row.label} · {catalog[row.skill][0]}</span>
                    <span className="mb-2 block text-xs text-[var(--text-mid)]">{evidenceLabel(row.evidence)}</span>
                    <textarea className={FIELD} rows={2} value={edits['growth-' + row.id] ?? row.plan}
                      onChange={(event) => setEdits((all) => ({ ...all, ['growth-' + row.id]: event.target.value }))} />
                  </label>
                )) : (
                  <p className="text-sm text-[var(--text-mid)]">No growth plans yet. Show student-level skill results to draft targeted practice.</p>
                )}
              </div>
            )}
            {activeMode === 'grades' && (
              <div className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-3">
                  <label className="text-xs font-semibold">Grading method
                    <select className={FIELD + ' mt-1'} value={grading} onChange={(event) => { setGrading(event.target.value); setVerified({}); setEdits({}); }}>
                      <option value="goal">Full credit at target</option>
                      <option value="proportional">Proportional credit</option>
                    </select>
                  </label>
                  <label className="text-xs font-semibold">Target (% or SmartScore on a 0–100 scale)
                    <input className={FIELD + ' mt-1'} type="number" min="0" max="100" value={target} onChange={(event) => { setTarget(event.target.value); setVerified({}); setEdits({}); }} />
                  </label>
                  <label className="text-xs font-semibold">Points possible
                    <input className={FIELD + ' mt-1'} type="number" min="1" max="1000" value={points} onChange={(event) => { setPoints(event.target.value); setVerified({}); setEdits({}); }} />
                  </label>
                </div>
                {review.grades.length ? (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[34rem] text-left text-sm">
                      <thead className="border-b border-[var(--border)] text-xs"><tr><th scope="col" className="p-2">Student</th>
                        <th scope="col" className="p-2">Observed evidence</th><th scope="col" className="p-2">Draft points</th><th scope="col" className="p-2">Verified</th></tr></thead>
                      <tbody>{review.grades.map((grade) => {
                        const eligible = boundsOkay && grade.draft != null;
                        const corrected = edits[grade.id] ?? grade.draft;
                        const verifiedOkay = !live && eligible && corrected !== '' && Number(corrected) >= 0 && Number(corrected) <= Number(points);
                        return (
                          <tr className="border-b border-[var(--border)] align-top" key={grade.id}>
                            <td className="p-2">{grade.label}</td>
                            <td className="p-2">{grade.heading}<br /><span className="text-xs text-[var(--text-mid)]">{grade.status === 'ambiguous' ? 'Duplicate name' : evidenceLabel(grade)}</span></td>
                            <td className="p-2">
                              {eligible ? <input aria-label={'Draft points for ' + grade.label + ', ' + grade.heading}
                                type="number" min="0" max={points} step="0.01" className={FIELD + ' max-w-24'} value={corrected}
                                onChange={(event) => {
                                  setEdits((all) => ({ ...all, [grade.id]: event.target.value }));
                                  setVerified((all) => ({ ...all, [grade.id]: false }));
                                }} /> : <span className="text-xs">Pending</span>}
                            </td>
                            <td className="p-2"><input type="checkbox" disabled={!verifiedOkay} checked={verifiedOkay && !!verified[grade.id]}
                              aria-label={'Verify student and score for ' + grade.label + ', ' + grade.heading}
                              onChange={(event) => setVerified((all) => ({ ...all, [grade.id]: event.target.checked }))} /></td>
                          </tr>
                        );
                      })}</tbody>
                    </table>
                  </div>
                ) : <p className="text-sm text-[var(--text-mid)]">Share a scored activity with student-level results to see a draft.</p>}
                <p className="text-xs text-[var(--text-mid)]">{readyCount} verified · Drafts stay in this review session.</p>
              </div>
            )}
          </section>
        )}
      </div>
    </dialog>
  );
}

export default ShareReportPanel;
