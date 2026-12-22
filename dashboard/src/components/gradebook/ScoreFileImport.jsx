'use client';
// Import scores from a file (Phase 139): any site's report, downloaded as CSV or Excel. The server reads it with plain
// code and pairs names with the class list where it can tell; the teacher checks the columns and the pairs, and only
// then is anything stored. The import carries Lulia's student IDs and the scores, never a name.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useCloseGuard } from '@/components/CloseGuard';
import ReaderAssignments from './ReaderAssignments';
import SendHeadings from './SendHeadings';
import Link from 'next/link';
import { FileSpreadsheet, FileUp, Loader2, X } from 'lucide-react';
import { apiFetch, apiRequest } from '@/lib/api';
import { CATEGORY_LABELS, CATEGORY_ORDER } from '@/lib/gradebook.mjs';
import {
  SITES, columnPreview, importBody, importProblems, ireadyLines, optioncDestination, percent, pointsFor, readerScoreSummary, startingColumns,
  startingPairs, takenBy, weeklyGoal, withGoal,
} from '@/lib/scoreFile.mjs';

const input = 'w-full px-2.5 py-1.5 rounded-lg text-[13px] outline-none';
const inputStyle = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };
const th = 'text-left text-[11px] font-extrabold uppercase tracking-wide px-2 py-1.5';

function problem(e) {
  const text = String(e?.message || e || '');
  try {
    const detail = JSON.parse(text.replace(/^API \d+: /, ''))?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg.replace(/^Value error, /, '');
  } catch { /* not JSON */ }
  return 'That did not work. Try again.';
}

function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

async function readFile(classId, file, scoreColumn, signal, scoreTableTitle) {
  const form = new FormData();
  form.append('file', file);
  if (scoreTableTitle) {
    form.append('source', 'reader-table');
    form.append('assignment_title', scoreTableTitle);
  }
  if (scoreColumn !== null && scoreColumn !== undefined) form.append('score_column', String(scoreColumn));
  const res = await apiRequest(`/api/v1/gradebook/classes/${classId}/score-file/read`, {
    method: 'POST', body: form, signal,
  });
  if (!res.ok) throw new Error(`API ${res.status}: ${await res.text()}`);
  return res.json();
}

function Problem({ text, classId }) {
  if (!text) return null;
  return (
    <p className="mt-3 p-2.5 rounded-lg text-[12.5px]" style={{ background: 'rgba(239,68,68,0.08)', border: '1px solid #EF4444', color: '#B91C1C' }}>
      {text}
      {/Add from IXL/.test(text) && <> <Link href={`/grades/ixl?class=${encodeURIComponent(classId)}`} className="font-extrabold underline">Open Add from IXL</Link></>}
    </p>
  );
}

function Range({ preview }) {
  if (!preview.scores) return <span>No scores for your students</span>;
  const span = preview.low === preview.high ? percent(preview.low) : `${percent(preview.low)} to ${percent(preview.high)}`;
  return (
    <span>
      {preview.scores} {preview.scores === 1 ? 'score' : 'scores'} ({span})
      {preview.words > 0 && <>, {preview.words} not a score</>}
      {preview.over > 0 && <span className="font-extrabold" style={{ color: '#B45309' }}> · {preview.over} over full marks</span>}
    </span>
  );
}

function Columns({ reading, choices, setChoice, pairs, optionc }) {
  const fillable = reading.fillable || [];
  return (
    <table className="w-full mb-3">
      <thead><tr style={{ color: 'var(--text-light)' }}>
        <th className={th} />
        <th className={th}>Column in your gradebook</th>
        <th className={th}>Out of</th>
        <th className={th}>Worth</th>
        <th className={th}>Goes into</th>
      </tr></thead>
      <tbody>
        {choices.map((choice) => {
          const column = reading.columns.find((c) => c.id === choice.id);
          const target = fillable.find((f) => f.key === choice.fill);
          const preview = columnPreview(column, choice, pairs);
          const unsure = column.plain && !column.sure;
          return (
            <tr key={choice.id} style={{ borderTop: '1px solid var(--border)', opacity: choice.on ? 1 : 0.6 }} className="align-top">
              <td className="px-2 py-2">
                <input type="checkbox" checked={choice.on} onChange={(e) => setChoice(choice.id, { on: e.target.checked })}
                  aria-label={`Import ${column.heading}`} />
              </td>
              <td className="px-2 py-1.5 min-w-[220px]">
                <input value={choice.title} onChange={(e) => setChoice(choice.id, { title: e.target.value.slice(0, 120) })}
                  disabled={Boolean(choice.fill)} className={input} style={inputStyle} aria-label="Column name" />
                {optionc && (
                  <select aria-label={`Kind of work for ${choice.title}`} className={`${input} mt-1`} style={inputStyle}
                    disabled={Boolean(target)} value={target?.category || choice.category}
                    onChange={(e) => setChoice(choice.id, { category: e.target.value })}>
                    {CATEGORY_ORDER.map((c) => <option key={c} value={c}>{CATEGORY_LABELS[c]}</option>)}
                  </select>
                )}
                <p className="text-[11.5px] mt-1" style={{ color: 'var(--text-light)' }}>
                  {optionc && column.title !== choice.title && <>OptionC · {column.title} · </>}
                  {!optionc && column.heading !== choice.title && <>File: {column.heading} · </>}
                  <Range preview={preview} />
                  {column.date && <> · {column.date}</>}
                  {Object.keys(column.tries || {}).length > 0 && <> · best of each student&apos;s tries</>}
                </p>
              </td>
              <td className="px-2 py-1.5 w-[96px]">
                {column.plain ? (
                  <>
                    <input inputMode="decimal" value={choice.outOf} onChange={(e) => setChoice(choice.id, { outOf: e.target.value })}
                      className={input} style={{ ...inputStyle, ...(unsure ? { borderColor: '#D97706', background: '#FFFBEB' } : {}) }}
                      aria-label="What the scores are out of" />
                    {unsure && <p className="text-[11px] mt-1 font-bold" style={{ color: '#B45309' }}>Check this</p>}
                    {column.cap && <p className="text-[11px] mt-1" style={{ color: 'var(--text-light)' }}>the goal</p>}
                  </>
                ) : (
                  <span className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>{column.kind === 'percent' ? 'Percent' : 'In the file'}</span>
                )}
              </td>
              <td className="px-2 py-1.5 w-[90px]">
                <input inputMode="decimal" disabled={Boolean(target?.review_token && target.points_possible)}
                  value={choice.worth} onChange={(e) => setChoice(choice.id, { worth: e.target.value })}
                  className={input} style={inputStyle} aria-label="Points it is worth" />
              </td>
              <td className="px-2 py-1.5 w-[190px]">
                <select value={choice.fill} onChange={(e) => {
                  const fill = fillable.find((f) => f.key === e.target.value);
                  if (optionc) return setChoice(choice.id, optioncDestination(column, fill));
                  setChoice(choice.id, { fill: e.target.value, ...(fill ? { title: fill.title, ...(fill.points_possible ? { worth: String(fill.points_possible) } : {}) } : {}) });
                }} className={input} style={inputStyle} aria-label="Gradebook column it goes into">
                  <option value="">A new column</option>
                  {fillable.map((f) => <option key={f.key} value={f.key}>
                    {f.imported ? 'Update: ' : 'Fill: '}{f.title}
                    {reading.reader_table || optionc ? [' · ', f.due_date || 'Undated', f.category && ' · ' + (CATEGORY_LABELS[f.category] || f.category)] : ''}
                  </option>)}
                </select>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function People({ reading, pairs, setPair }) {
  const [showMatched, setShowMatched] = useState(false);
  const byId = Object.fromEntries(reading.roster.map((s) => [s.student_id, s]));
  const matched = reading.people.filter((p) => p.student_id && pairs[p.key] === p.student_id);
  const rest = reading.people.filter((p) => !matched.includes(p));
  const close = matched.filter((p) => p.how === 'close');
  const options = (person) => {
    const taken = takenBy(pairs, person.key);
    return reading.roster.filter((s) => !taken.has(s.student_id));
  };
  return (
    <div className="mb-3">
      <p className="text-[13px] font-extrabold mb-1" style={{ color: 'var(--text-dark)' }}>Students</p>
      <p className="text-[12.5px] mb-2" style={{ color: 'var(--text-mid)' }}>
        {matched.length} of {reading.people.length} matched to your class list by name.{' '}
        {matched.length > 0 && (
          <button type="button" onClick={() => setShowMatched(!showMatched)} className="font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
            {showMatched ? 'Hide them' : 'Show them'}
          </button>
        )}
      </p>
      {(showMatched ? matched : close).map((p) => (
        <div key={p.key} className="flex items-center gap-2 text-[12.5px] py-0.5">
          <span className="w-[200px] truncate" style={{ color: 'var(--text-dark)' }}>{p.name}</span>
          <span style={{ color: 'var(--text-light)' }}>→</span>
          <span className="font-bold" style={{ color: 'var(--text-dark)' }}>{byId[p.student_id]?.name}</span>
          {p.how === 'close' && <span className="text-[11px] font-extrabold px-1.5 rounded" style={{ background: '#FFF4D6', color: '#5C4300' }}>check</span>}
          <button type="button" onClick={() => setPair(p.key, '')} className="text-[11.5px] underline" style={{ color: 'var(--text-light)' }}>Leave out</button>
        </div>
      ))}
      {rest.length > 0 && (
        <div className="mt-2 rounded-xl p-2.5" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
          <p className="text-[12.5px] font-bold mb-1.5" style={{ color: 'var(--text-dark)' }}>
            Not matched: choose who each one is, or leave them out
          </p>
          <div className="max-h-[220px] overflow-y-auto">
            {rest.map((p) => (
              <div key={p.key} className="flex items-center gap-2 py-0.5">
                <span className="w-[200px] truncate text-[12.5px]" style={{ color: 'var(--text-dark)' }}>{p.name}</span>
                <select value={pairs[p.key] || ''} onChange={(e) => setPair(p.key, e.target.value)}
                  className="px-2 py-1 rounded-lg text-[12.5px] bg-white" style={inputStyle} aria-label={`Who ${p.name} is`}>
                  <option value="">Leave out</option>
                  {options(p).map((s) => <option key={s.student_id} value={s.student_id}>{s.class_number != null ? `${s.class_number}. ` : ''}{s.name}</option>)}
                </select>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function ScoreReview({ reading, choices, pairs }) {
  const columns = choices.filter((choice) => choice.on).map((choice) => ({
    choice, column: reading.columns.find((item) => item.id === choice.id),
    destination: reading.fillable?.find(item => item.key === choice.fill),
  }));
  const roster = new Map(reading.roster.map((student) => [student.student_id, student.name]));
  if (!columns.length) return null;
  return (
    <details className="mb-3 text-[12.5px]" open>
      <summary className="cursor-pointer font-extrabold">Review scores by student</summary>
      <div className="mt-2 max-h-60 overflow-auto">
        <table className="w-full border-collapse">
          <thead className="sticky top-0 z-10 bg-[var(--warm-card)]">
            <tr><th scope="col" className={`${th} sticky left-0 bg-[var(--warm-card)]`}>Lulia student</th>
              {columns.map(({ choice, column }) => <th key={choice.id} scope="col" className={th}>
                {choice.title}
                {reading.optionc_export && column.date && <span className="block font-normal">{column.date}</span>}
              </th>)}
            </tr>
          </thead>
          <tbody>
            {reading.people.filter((person) => reading.reader_table || pairs[person.key]).map((person) => {
              const target = roster.get(pairs[person.key]);
              return (
                <tr key={person.key} className="border-t border-[var(--border)]">
                  <th scope="row" className="sticky left-0 min-w-40 p-2 text-left bg-[var(--warm-card)]">{target || person.name}
                    {!target && <span className="block font-normal">No student selected</span>}
                  </th>
                  {columns.map(({ choice, column, destination }) => {
                    const raw = column.values[person.key];
                    const score = pointsFor(raw, choice.outOf, choice.worth, column.cap);
                    const missing = reading.reader_table ? (raw === 'Excused' ? 'Excused' : raw ? 'Unrecognized' : 'Blank') : '—';
                    const before = destination?.marks?.[pairs[person.key]];
                    const old = before?.status === 'score' ? before.points : before?.status;
                    const change = !target || score === null ? 'No update' : before?.typed ? 'Keep teacher mark · ' + old
                      : before ? 'Current · ' + old : 'New score';
                    return <td key={choice.id} className="min-w-24 p-2">
                      {score === null ? missing : score + ' / ' + choice.worth}
                      <span className="block text-[11.5px] text-[var(--text-mid)]">{change}</span>
                    </td>;
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </details>
  );
}

export default function ScoreFileImport({ classId, initialFile, optioncClass, scoreTableTitle, scoreTableClass, onClose, onSaved }) {
  const picker = useRef(null);
  const readerImportId = useRef(null);
  const [file, setFile] = useState(null);
  const [reading, setReading] = useState(null);
  const optionc = Boolean(optioncClass || reading?.optionc_export);
  const review = optionc || Boolean(scoreTableTitle);
  const destinationName = optioncClass || scoreTableClass || (optionc && reading?.class?.name);
  const inline = Boolean(initialFile);
  const reviewTitle = inline ? 'Review scores' : optionc ? 'Import OptionC grades into Lulia' : 'Import scores from a file';
  const [choices, setChoices] = useState([]);
  const [pairs, setPairs] = useState({});
  const [site, setSite] = useState('');
  const [category, setCategory] = useState('classwork');
  const [day, setDay] = useState(() => initialFile ? '' : today());
  const [markMissing, setMarkMissing] = useState(false);
  const [goal, setGoal] = useState('');
  const [busy, setBusy] = useState(Boolean(initialFile));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const start = useCallback((result) => {
    const next = optioncClass ? { ...result, optionc_export: true } : result;
    setReading(next);
    setChoices(startingColumns(next));
    setPairs(startingPairs(next));
    setSite(next.site || '');
    setGoal(next.iready ? String(next.iready.goal) : '');
  }, [optioncClass]);

  useEffect(() => {
    if (!initialFile) return undefined;
    const controller = new AbortController();
    setFile(initialFile);
    readFile(classId, initialFile, null, controller.signal, scoreTableTitle).then((next) => {
      if (controller.signal.aborted) return;
      if (next.class?.class_id !== classId || next.class?.name !== destinationName
          || !(scoreTableTitle ? next.reader_table : next.optionc_export)) {
        setError('The class or report changed. Check the destination and review again.');
        return;
      }
      start(next);
    }).catch((e) => {
      if (!controller.signal.aborted) setError(problem(e));
    }).finally(() => {
      if (!controller.signal.aborted) setBusy(false);
    });
    return () => controller.abort();
  }, [classId, destinationName, initialFile, scoreTableTitle, start]);

  async function choose(chosen) {
    if (!chosen) return;
    setBusy(true); setError(null);
    try {
      setFile(chosen);
      const next = await readFile(classId, chosen, null);
      if (next.optionc_export) {
        setMarkMissing(false);
        setDay('');
      } else if (optionc) setDay(today());
      start(next);
    } catch (e) { setError(problem(e)); setReading(null); }
    setBusy(false);
    if (picker.current) picker.current.value = '';
  }

  async function switchScores(index) {
    setBusy(true); setError(null);
    try { start(await readFile(classId, file, Number(index))); } catch (e) { setError(problem(e)); }
    setBusy(false);
  }

  const problems = useMemo(() => reading ? importProblems(reading, choices, pairs) : [], [reading, choices, pairs]);
  const chosen = choices.filter((c) => c.on).length;
  const summary = useMemo(() => inline && reading ? readerScoreSummary(reading, choices, pairs) : null,
    [inline, reading, choices, pairs]);
  const needsDate = optionc && choices.some((choice) => choice.on && !choice.fill && !reading?.columns.find((column) => column.id === choice.id)?.date);
  const iready = reading?.layout === 'iready';
  const blocked = problems[0] || (needsDate && !day ? 'Choose a date for assignments that have no date in OptionC.' : '')
    || (iready && weeklyGoal(goal) === null ? 'Say how many lessons a student should pass each week (1 to 20).' : '');

  // One goal for every week of an i-Ready file; a single week can still be changed in its own row.
  function changeGoal(text) {
    setGoal(text);
    const next = weeklyGoal(text);
    if (next !== null) setChoices((list) => withGoal(reading, list, next));
  }

  async function save() {
    if (!reading || busy) return;
    if (blocked) { setError(blocked); return; }
    setBusy(true); setSaving(true); setError(null);
    try {
      const body = importBody({ reading, choices, pairs, site, category, day, markMissing: !review && markMissing });
      if (scoreTableTitle) {
        readerImportId.current ||= crypto.randomUUID();
        body.source = 'reader-table';
        body.reader_import_id = readerImportId.current;
      }
      const result = await apiFetch(`/api/v1/gradebook/classes/${classId}/score-file`, { method: 'PUT', body: JSON.stringify(body) });
      onSaved(result);
    } catch (e) { setError(problem(e)); setBusy(false); setSaving(false); }
  }

  // A file read and checked, not imported yet: closing asks first.
  const { requestClose, guard } = useCloseGuard(Boolean(reading), onClose, { what: 'these scores' });

  const setChoice = (id, change) => setChoices((list) => list.map((c) => (c.id === id ? { ...c, ...change } : c)));
  const setPair = (key, sid) => setPairs((all) => ({ ...all, [key]: sid }));
  const sample = reading?.columns?.find((c) => choices.find((x) => x.id === c.id && x.on));
  const sampleChoice = sample && choices.find((x) => x.id === sample.id);
  const sampleValues = sample ? Object.values(sample.values || {}).filter((raw) => pointsFor(raw, sampleChoice.outOf, sampleChoice.worth, sample.cap) !== null) : [];
  // A week counted against a goal is explained better by a student who passed something than by a 0.
  const sampleRaw = (sample?.cap && sampleValues.find((raw) => Number(raw) > 0)) || sampleValues[0];

  return (
    <div className={inline ? '' : 'fixed inset-0 bg-black/40 flex items-center justify-center z-50'}
      onClick={inline || saving ? undefined : requestClose}>
      <div className={inline ? 'min-w-0' : 'rounded-card w-full max-w-3xl mx-4 max-h-[92vh] overflow-hidden flex flex-col'}
        style={inline ? undefined : { background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
        onClick={e => e.stopPropagation()} role={inline ? 'region' : 'dialog'} aria-modal={inline ? undefined : true} aria-label={reviewTitle}>
        {inline ? (
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[var(--cream)] p-3 text-sm">
            <p>Import into <strong>{destinationName}</strong></p>
            <button type="button" disabled={saving} className="font-bold underline" onClick={requestClose}>Change class</button>
          </div>
        ) : (
          <div className="px-5 pt-5 pb-3 flex items-start justify-between gap-3">
            <div>
              <h3 className="font-serif text-[20px] leading-tight" style={{ color: 'var(--text-dark)' }}>
                {reviewTitle}
              </h3>
              <p className="text-[12px] mt-0.5" style={{ color: 'var(--text-light)' }}>
                {destinationName ? `Importing into ${destinationName}` : 'From i-Ready, Quizlet, Khan Academy, a Google Form, a quiz game, or any site that downloads a report.'}
              </p>
            </div>
            <button type="button" onClick={requestClose} disabled={saving} aria-label="Close" style={{ color: 'var(--text-light)' }}><X className="w-5 h-5" /></button>
          </div>
        )}

        {/* The part that scrolls is a div: Chrome does not scroll a fieldset whose height comes from the window around it,
            so a long file's last lines sat under the buttons where nobody could reach them. */}
        <div className={inline ? 'min-w-0' : 'min-w-0 min-h-0 flex-1 overflow-y-auto px-5 pb-4'}>
        <fieldset disabled={saving} className={inline ? 'min-w-0 pb-4' : 'min-w-0'}>
          <input ref={picker} type="file" accept=".csv,.txt,.tsv,.xlsx" className="hidden" onChange={(e) => choose(e.target.files?.[0])} />
          {!reading && initialFile ? (
            busy && <p role="status">Matching scores to your class list…</p>
          ) : !reading ? (
            <div className="rounded-2xl p-4" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
              <ol className="ml-5 list-decimal space-y-1 text-[13px]" style={{ color: 'var(--text-dark)' }}>
                <li>On the site, open your class&apos;s scores and download them as a CSV or Excel file.</li>
                <li>Choose that file here. Lulia reads it with no AI and matches the names to your class list.</li>
                <li>Check the columns and the names, then import. Nothing goes in before that.</li>
              </ol>
              <button type="button" disabled={busy} onClick={() => picker.current?.click()}
                className="action-primary mt-3 px-4 py-2 rounded-xl text-[13px] font-extrabold inline-flex items-center gap-1.5">
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileUp className="w-4 h-4" />} Choose a file
              </button>
              <p className="mt-3 text-[13px]" style={{ color: 'var(--text-mid)' }}>
                In OptionC, select <strong>All Assignments</strong> and one class, click <strong>Go</strong>, then export to Excel.
                Choose the downloaded file here without editing it.
              </p>
              <Link href="/grades/optionc" className="mt-1 block text-[13px] font-bold text-[var(--coral)] underline">Import from OptionC with Lulia Reader</Link>
            </div>
          ) : (
            <>
              {!inline && <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mb-3 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
                <span className="inline-flex items-center gap-1 font-bold" style={{ color: 'var(--text-dark)' }}>
                  <FileSpreadsheet className="w-4 h-4" /> {file?.name}{reading.sheet ? ` (${reading.sheet})` : ''}
                </span>
                <button type="button" disabled={busy} onClick={() => picker.current?.click()} className="font-extrabold underline underline-offset-2" style={{ color: 'var(--coral)' }}>
                  Choose another file
                </button>
                {busy && <Loader2 className="w-4 h-4 animate-spin" />}
              </div>}
              {reading.hint === 'ixl' && (
                <p className="mb-3 p-2.5 rounded-lg text-[12.5px]" style={{ background: '#FFF4D6', border: '1px solid #E8C877', color: '#5C4300' }}>
                  This looks like an IXL file. <Link href={`/grades/ixl?class=${encodeURIComponent(classId)}`} className="font-extrabold underline">Add from IXL</Link> grades
                  it with your SmartScore goal instead. You can still import it here as plain scores.
                </p>
              )}

              {(!optionc || needsDate) && <div className="grid sm:grid-cols-3 gap-2 mb-3">
                {!review && <label className="block text-[11px] font-bold" style={{ color: 'var(--text-light)' }}>Where is it from?
                  <input list="score-file-sites" value={site} onChange={(e) => setSite(e.target.value.slice(0, 60))} placeholder="i-Ready"
                    className={`${input} mt-1`} style={inputStyle} />
                  <datalist id="score-file-sites">{SITES.map((s) => <option key={s} value={s} />)}</datalist>
                </label>}
                {!optionc && <label className="block text-[11px] font-bold" style={{ color: 'var(--text-light)' }}>Kind of work
                  <select value={category} onChange={(e) => setCategory(e.target.value)} className={`${input} mt-1`} style={inputStyle}>
                    {CATEGORY_ORDER.map((c) => <option key={c} value={c}>{CATEGORY_LABELS[c]}</option>)}
                  </select>
                </label>}
                <label className="block text-[11px] font-bold" style={{ color: 'var(--text-light)' }}>
                  {optionc ? 'Date for undated assignments' : 'Date'}
                  <input type="date" value={day} onChange={(e) => setDay(e.target.value)} className={`${input} mt-1`} style={inputStyle} />
                </label>
              </div>}

              {iready && (
                <div className="mb-3 rounded-xl p-3" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
                  <p className="text-[13px] font-extrabold" style={{ color: 'var(--text-dark)' }}>i-Ready lessons, a week at a time</p>
                  <label className="flex flex-wrap items-center gap-2 text-[12.5px] mt-1" style={{ color: 'var(--text-dark)' }}>
                    Each week is one column. Full marks for passing
                    <input inputMode="numeric" value={goal} onChange={(e) => changeGoal(e.target.value)} aria-label="Lessons to pass each week"
                      className="w-14 px-2 py-1 rounded-lg text-[12.5px] text-center bg-white" style={inputStyle} />
                    {weeklyGoal(goal) === 1 ? 'lesson' : 'lessons'} that week. Passing more is still full marks.
                  </label>
                  {ireadyLines(reading).map((line) => (
                    <p key={line} className="text-[12px] mt-1" style={{ color: 'var(--text-mid)' }}>{line}</p>
                  ))}
                </div>
              )}

              {reading.layout === 'long' && reading.score_columns.length > 1 && (
                <label className="flex items-center gap-2 text-[12.5px] mb-2" style={{ color: 'var(--text-mid)' }}>
                  The file has a row for each try. Scores from
                  <select value={reading.score_column ?? ''} onChange={(e) => switchScores(e.target.value)} disabled={busy}
                    className="px-2 py-1 rounded-lg text-[12.5px] bg-white" style={inputStyle}>
                    {reading.score_columns.map((s) => <option key={s.index} value={s.index}>{s.heading}</option>)}
                  </select>
                </label>
              )}

              <div className="flex items-center gap-3 mb-1">
                <p className="text-[13px] font-extrabold" style={{ color: 'var(--text-dark)' }}>
                  {inline ? 'Assignments' : optionc ? 'OptionC assignments' : iready ? 'Weeks and assigned lessons in the file'
                    : reading.layout === 'long' ? `Each ${(reading.activity_heading || 'activity').toLowerCase()} in the file` : 'Columns of scores in the file'}
                </p>
                {choices.length > 3 && (
                  <>
                    <button type="button" onClick={() => setChoices((l) => l.map((c) => ({ ...c, on: true })))} className="text-[12px] font-extrabold underline" style={{ color: 'var(--coral)' }}>Select all</button>
                    <button type="button" onClick={() => setChoices((l) => l.map((c) => ({ ...c, on: false })))} className="text-[12px] font-extrabold underline" style={{ color: 'var(--coral)' }}>Clear selection</button>
                  </>
                )}
              </div>
              {inline ? (
                <ReaderAssignments reading={reading} choices={choices} setChoice={setChoice} pairs={pairs} />
              ) : (
                <div className="overflow-x-auto">
                  <Columns reading={reading} choices={choices} setChoice={setChoice} pairs={pairs} optionc={optionc} />
                </div>
              )}
              {reading.more_columns > 0 && (
                <p className="text-[12px] mb-3" style={{ color: 'var(--text-mid)' }}>
                  The file has {reading.more_columns} more. Lulia shows the first {reading.columns.length}: download fewer at a time to import the rest.
                </p>
              )}
              {reading.left_out?.length > 0 && (
                <p className="text-[12px] mb-3" style={{ color: 'var(--text-mid)' }}>
                  Left out: {reading.left_out.join(', ')}. These are test levels, which say where a student stands. They are not grades.
                </p>
              )}
              {!inline && sampleRaw && (
                <p className="text-[12px] mb-3" style={{ color: 'var(--text-mid)' }}>
                  For example, {sampleRaw}{sample.cap ? (Number(sampleRaw) === 1 ? ' lesson passed' : ' lessons passed') : ''} in {sampleChoice.title} becomes {pointsFor(sampleRaw, sampleChoice.outOf, sampleChoice.worth, sample.cap)} of {sampleChoice.worth} points.
                </p>
              )}

              {reading.conflicts?.length > 0 && (
                <p role="status" className="my-2 text-[13px] font-bold">
                  Repeated names were skipped. Check {reading.conflicts.join(', ')} in the source report.
                </p>
              )}
              <People reading={reading} pairs={pairs} setPair={setPair} />
              {review && <ScoreReview reading={reading} choices={choices} pairs={pairs} />}

              {!review && <fieldset className="text-[12.5px]" style={{ color: 'var(--text-dark)' }}>
                <legend className="font-extrabold mb-1">Students on your class list with no score in a column</legend>
                <label className="flex items-center gap-2"><input type="radio" checked={!markMissing} onChange={() => setMarkMissing(false)} /> Leave their cells as they are</label>
                <label className="flex items-center gap-2"><input type="radio" checked={markMissing} onChange={() => setMarkMissing(true)} /> Mark them missing</label>
                {iready && <p className="mt-1" style={{ color: 'var(--text-mid)' }}>In a week, a student who finished no lesson has no score. A student who finished lessons and passed none has a 0.</p>}
              </fieldset>}
              <p className="text-[11.5px] mt-2" style={{ color: 'var(--text-light)' }}>
                {review ? 'Blank, hidden, missing, and excused scores are left alone. Scores you typed in Lulia are kept.'
                  : 'A score you typed yourself is never replaced. Importing the same file again later updates these columns.'}
              </p>
            </>
          )}
          <Problem text={error} classId={classId} />
          {/* A file that read wrong, or would not read: its headings can go to Lulia so it learns the layout. */}
          {!inline && !optionc && file && !busy && (reading || error) && (
            <SendHeadings key={`${file.name}:${file.size}:${file.lastModified}`} classId={classId} file={file} site={site}
              refused={!reading} problem={problem} />
          )}
        </fieldset>
        </div>

        <div className={inline ? 'sticky bottom-0 z-10 flex flex-wrap items-center gap-2 bg-[var(--warm-card)] py-4' : 'px-5 py-4 flex items-center gap-2'} style={{ borderTop: '1px solid var(--border)' }}>
          {summary && !blocked && <p className="text-sm" role="status">
            <strong>{summary.scores} {summary.scores === 1 ? 'score' : 'scores'} · {summary.skipped} skipped</strong>
            {summary.kept > 0 && <> · {summary.kept} teacher {summary.kept === 1 ? 'mark' : 'marks'} kept</>}
            <span className="block text-[var(--text-mid)]">{destinationName}</span>
          </p>}
          {reading && blocked && <span className="text-[12px]" style={{ color: '#B45309' }}>{blocked}</span>}
          <button type="button" onClick={requestClose} disabled={saving} className="ml-auto px-4 py-2 rounded-xl text-[13px] font-semibold"
            style={{ color: 'var(--text-mid)', border: '1px solid var(--border)', background: 'var(--warm-card)' }}>Cancel</button>
          {reading && (
            <button type="button" onClick={save} disabled={busy || Boolean(blocked)}
              className="action-primary px-4 py-2 rounded-xl text-[13px] font-semibold flex items-center gap-2 disabled:opacity-60">
              {busy && <Loader2 className="w-4 h-4 animate-spin" />} Import {chosen} {inline ? (chosen === 1 ? 'assignment' : 'assignments') : (chosen === 1 ? 'column' : 'columns')}
            </button>
          )}
        </div>
        {guard}
      </div>
    </div>
  );
}
