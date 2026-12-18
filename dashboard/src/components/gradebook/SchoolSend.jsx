'use client';
// Send a column to the school's own gradebook (Phase 101), with a Reader or bookmark option for OptionC:
// - a gradebook that imports scores gets a file, either made by Lulia or the gradebook's own exported file filled in;
// - a gradebook that does not gets the scores in its own order, to type down the column.
// The school's student list is pasted once and paired with Lulia's class list by code, never by a model.
import ExportIcon from '@/components/exports/ExportIcon';
import { useEffect, useRef, useState } from 'react';
import { useCloseGuard } from '@/components/CloseGuard';
import { hasEntries } from '@/lib/closeGuard.mjs';
import { Check, ClipboardCopy, Download, FileUp, Loader2, X } from 'lucide-react';
import { apiFetch, apiRequest } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { BOOKMARK_NAME, scoresForBookmark } from '@/lib/schoolFill.mjs';
import BookmarkDragHint from '@/components/bookmarks/BookmarkDragHint';
import { NewestBookmarkLink } from '@/components/bookmarks/LuliaBookmark';
import { LULIA_BOOKMARK_VERSION, bookmarkHere, keepBookmark, luliaBookmarkHref } from '@/lib/luliaBookmark.mjs';

const input = 'w-full px-3 py-2 rounded-xl text-[13px] outline-none';
const inputStyle = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };
const pill = 'px-3 py-2 rounded-xl text-[12.5px] font-extrabold inline-flex items-center gap-1.5';
const quiet = { background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' };
const primary = 'action-primary px-4 py-2 rounded-xl text-[13px] font-extrabold inline-flex items-center gap-1.5';
const th = 'text-left text-[11px] font-extrabold uppercase tracking-wide px-2 py-1.5';
const td = 'px-2 py-1.5 text-[12.5px]';

function problem(e) {
  const text = String(e?.message || e || '');
  try {
    const detail = JSON.parse(text.replace(/^API \d+: /, ''))?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg.replace(/^Value error, /, '');
  } catch { /* not JSON */ }
  return 'That did not work. Try again.';
}

function when(iso) {
  const d = new Date(iso);
  return `${d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })} at ${d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })}`;
}

function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url; link.download = name; link.click();
  URL.revokeObjectURL(url);
}

const authed = apiRequest;

function Lines({ rows }) {
  const numbers = rows.some((r) => r.school_id || r.number);
  return (
    <table className="w-full mb-3">
      <thead><tr style={{ color: 'var(--text-light)' }}>
        <th className={th}>#</th><th className={th}>Student</th>{numbers && <th className={th}>Number</th>}<th className={th}>Score</th>
      </tr></thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i} style={{ borderTop: '1px solid var(--border)' }}>
            <td className={td} style={{ color: 'var(--text-light)' }}>{r.position || i + 1}</td>
            <td className={td} style={{ color: 'var(--text-dark)' }}>{r.name}</td>
            {numbers && <td className={td} style={{ color: 'var(--text-mid)' }}>{r.school_id || r.number || '–'}</td>}
            <td className={td}>{r.value ? <b className="text-[15px]" style={{ color: 'var(--text-dark)' }}>{r.value}</b>
              : <span className="text-[12px]" style={{ color: 'var(--text-light)' }}>blank · {r.note}</span>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// The 🟧 Lulia Fill bookmark, dragged to the bookmarks bar once. Its address is code, which React will not put in an
// href itself, so it is set on the element after it is drawn. Once the teacher says it is on the bar, this browser
// remembers it and the setup folds away to one line.

function BookmarkSteps({ short, readerEnabled = false }) {
  const copyLabel = readerEnabled ? 'Copy for Reader' : 'Copy for the bookmark';
  const link = useRef(null);
  const [ready, setReady] = useState(false);
  const [copied, setCopied] = useState(false);
  useEffect(() => { setReady(bookmarkHere(window.localStorage).onBar); }, []);
  useEffect(() => { link.current?.setAttribute('href', luliaBookmarkHref(window.location.origin)); }, [ready]);
  const keep = (value) => { setReady(value); keepBookmark(window.localStorage, value); };
  async function copyBookmark() {
    try { await navigator.clipboard.writeText(luliaBookmarkHref(window.location.origin)); setCopied(true); } catch { setCopied(false); }
  }
  if (ready) {
    return (
      <p className="text-[12.5px] mb-3" style={{ color: 'var(--text-mid)' }}>
        Press <b>{copyLabel}</b>, then click <b>{BOOKMARK_NAME}</b> on {short}&apos;s grades page. <NewestBookmarkLink />{' '}
        <button type="button" onClick={() => keep(false)} className="font-bold underline" style={{ color: 'var(--text-light)' }}>Set it up again</button>
      </p>
    );
  }
  return (
    <div className="rounded-xl p-3 mb-3 text-[12.5px]" style={{ background: 'white', border: '2px solid var(--coral)', color: 'var(--text-mid)' }}>
      <p className="font-extrabold mb-1.5" style={{ color: 'var(--text-dark)' }}>One click in {short}</p>
      <BookmarkDragHint name={BOOKMARK_NAME} />
      <ol className="list-decimal ml-5 space-y-1">
        <li>Once: show your bookmarks bar (Ctrl+Shift+B), then drag this button onto it.{' '}
          <a ref={link} onClick={(e) => e.preventDefault()} draggable
            className="inline-block px-2.5 py-1 rounded-lg text-[12px] font-extrabold cursor-grab align-middle"
            style={{ background: 'var(--coral)', color: 'white' }}>{BOOKMARK_NAME}</a>
          <span className="block text-[11.5px] mt-0.5" style={{ color: 'var(--text-light)' }}>
            Already have 🟧 Lulia Fill? Right-click it on your bar and choose Delete: 🟧 Lulia fills grades and reads IXL.
            No bookmarks bar? Press Ctrl+Shift+B. Dragging does not work?{' '}
            <button type="button" onClick={copyBookmark} className="font-bold underline" style={{ color: 'var(--text-mid)' }}>Copy the bookmark</button>
            {copied ? <>, then press Ctrl+Shift+O, choose ⋮ › Add new bookmark, name it {BOOKMARK_NAME} and paste it as the URL.</> : '.'}
          </span></li>
        <li>Press <b>{copyLabel}</b> below.</li>
        <li>In {short}, open this assignment&apos;s grades page and click <b>{BOOKMARK_NAME}</b>. Check the yellow boxes, then press Save Grades.</li>
      </ol>
      <p className="text-[11.5px] mt-2" style={{ color: 'var(--text-light)' }}>
        You only do this once: after your first copy, Lulia shows just a one-line reminder here on this computer.{' '}
        If clicking it does nothing, your school&apos;s Chrome may block bookmarks like this one. Where your school allows it, use it
        in a personal Chrome profile; otherwise type the scores from the list below.
      </p>
    </div>
  );
}

export default function SchoolSendModal({ classId, column, onClose, onToast }) {
  const { classes } = useClassContext();
  const base = `/api/v1/gradebook/classes/${classId}/school`;
  const columnPath = `${base}/columns/${encodeURIComponent(column.key)}`;
  const [stage, setStage] = useState('loading');
  const [setup, setSetup] = useState(null);
  const [system, setSystem] = useState('');
  const [text, setText] = useState('');
  const [rows, setRows] = useState([]);
  const [preview, setPreview] = useState(null);
  const readerEnabled = preview?.reader_grade_fill === true;
  const [filled, setFilled] = useState(null);       // { file, report }
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const picker = useRef(null);

  async function loadPreview() {
    setPreview(await apiFetch(columnPath)); setStage('send');
  }

  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const s = await apiFetch(base);
        if (!live) return;
        setSetup(s); setSystem(s.system || '');
        if (s.system) await loadPreview(); else setStage('choose');
      } catch (e) { if (live) { setError(problem(e)); setStage('choose'); } }
    })();
    return () => { live = false; };
  }, [classId, column.key]); // eslint-disable-line react-hooks/exhaustive-deps

  // A pasted student list, or its pairs, not saved yet: closing asks first.
  const unsaved = (stage === 'setup' && hasEntries(text)) || stage === 'pairs';
  const { requestClose, guard } = useCloseGuard(unsaved, onClose, { what: "your school's student list" });

  const chosen = setup?.systems.find((s) => s.id === system);
  const label = chosen?.short || 'your gradebook';

  async function keepSystem(next) {
    const s = await apiFetch(base, { method: 'PUT', body: JSON.stringify({ system: next }) });
    setSetup(s);
  }

  async function readList() {
    if (!system) { setError('Choose your school\'s gradebook first.'); return; }
    setBusy(true); setError(null);
    try {
      const r = await apiFetch(`${base}/read`, { method: 'POST', body: JSON.stringify({ text }) });
      setRows(r.rows); setStage('pairs');
    } catch (e) { setError(problem(e)); }
    setBusy(false);
  }

  async function savePairs() {
    setBusy(true); setError(null);
    try {
      setSetup(await apiFetch(base, { method: 'PUT', body: JSON.stringify({
        system, rows: rows.map((r) => ({ name: r.name, school_id: r.school_id || null, student_id: r.student_id || null })) }) }));
      await loadPreview();
    } catch (e) { setError(problem(e)); }
    setBusy(false);
  }

  async function changeSystem(next) {
    if (!next) { setError('Choose your school\'s gradebook first.'); return; }
    setSystem(next); setError(null); setBusy(true);
    try { await keepSystem(next); await loadPreview(); } catch (e) { setError(problem(e)); }
    setBusy(false);
  }

  // The gradebook's own exported file: see what Lulia would fill, then download it filled.
  async function fillOwnFile(file) {
    if (!file) return;
    if (!system) { setError('Choose your school\'s gradebook first.'); return; }
    setBusy(true); setError(null);
    try {
      await keepSystem(system);
      const form = new FormData();
      form.append('file', file); form.append('mode', 'preview');
      const report = await (await authed(`${columnPath}/fill`, { method: 'POST', body: form })).json();
      setFilled({ file, report }); setStage('fill');
    } catch (e) { setError(problem(e)); }
    setBusy(false);
    if (picker.current) picker.current.value = '';
  }

  async function downloadFilled() {
    setBusy(true); setError(null);
    try {
      const form = new FormData();
      form.append('file', filled.file); form.append('mode', 'file');
      const res = await authed(`${columnPath}/fill`, { method: 'POST', body: form });
      const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') || '')?.[1] || filled.file.name;
      saveBlob(await res.blob(), name);
      onToast(`Downloaded ${name}. Import it in ${label}.`);
      await loadPreview();
    } catch (e) { setError(problem(e)); }
    setBusy(false);
  }

  async function downloadMade() {
    setBusy(true); setError(null);
    try {
      const res = await authed(`${columnPath}/file`);
      const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') || '')?.[1] || 'scores.csv';
      saveBlob(await res.blob(), name);
      onToast(`Downloaded ${name}. Import it in ${preview.short}.`);
      await loadPreview();
    } catch (e) { setError(problem(e)); }
    setBusy(false);
  }

  async function copy() {
    setBusy(true); setError(null);
    try {
      await navigator.clipboard.writeText(preview.copy);
      await apiFetch(`${columnPath}/sent`, { method: 'POST', body: JSON.stringify({ route: 'copy' }) });
      onToast(`Copied ${preview.rows.length} lines in ${preview.list === 'school' ? 'your school list\'s order' : 'last-name order'}.`);
      await loadPreview();
    } catch (e) { setError(e?.name === 'NotAllowedError' ? 'Your browser would not copy. Try again.' : problem(e)); }
    setBusy(false);
  }

  // For the 🟧 Lulia Fill bookmark: each student's name and score, which the bookmark matches on the gradebook page.
  async function copyForBookmark() {
    setBusy(true); setError(null);
    try {
      const cls = (classes || []).find((c) => c.class_id === classId);
      if (!cls) { setError('Open an active class before copying grades.'); return; }
      const latest = await apiFetch(columnPath);
      if (latest.class?.class_id !== classId || latest.class.name !== cls.name) {
        setError('This class changed. Reload Grades and review the class before copying.');
        return;
      }
      const copy = scoresForBookmark(latest, cls, LULIA_BOOKMARK_VERSION, latest.reader_grade_fill === true);
      if (!latest.bookmark || copy !== scoresForBookmark(preview, cls, LULIA_BOOKMARK_VERSION, readerEnabled)) {
        setPreview(latest);
        setError('The destination or grades changed. Check the latest preview before copying.');
        return;
      }
      await navigator.clipboard.writeText(copy);
      // Copy for Reader does not mean the teacher installed the bookmark.
      if (!readerEnabled && !bookmarkHere(window.localStorage).onBar) keepBookmark(window.localStorage, true);
      await apiFetch(`${columnPath}/sent`, { method: 'POST', body: JSON.stringify({ route: 'copy' }) });
      onToast(readerEnabled ? `Copied ${preview.sending} ${preview.sending === 1 ? 'score' : 'scores'}. Open the assignment in OptionC, click Lulia Reader, choose Fill grades and paste to review.`
        : `Copied ${preview.sending} scores. In ${preview.short}, open the assignment's grades page and click ${BOOKMARK_NAME}.`);
      await loadPreview();
    } catch (e) { setError(e?.name === 'NotAllowedError' ? 'Your browser would not copy. Try again.' : problem(e)); }
    finally { setBusy(false); }
  }

  const ownFile = (main) => (
    <span>
      <input ref={picker} type="file" accept=".csv,.txt,.xlsx" className="hidden" onChange={(e) => fillOwnFile(e.target.files?.[0])} />
      <button type="button" disabled={busy} onClick={() => picker.current?.click()} className={main ? primary : pill} style={main ? undefined : quiet}>
        <FileUp className="w-4 h-4" /> Fill the file {label} gives you</button>
    </span>
  );
  // A gradebook whose import file Lulia must make itself (no file of its own to fill) needs the students' IDs once.
  const needsIds = preview && preview.needs_numbers && !preview.numbers;

  const title = stage === 'choose' ? 'Your school\'s gradebook' : stage === 'setup' || stage === 'pairs' ? 'Add your school\'s student list'
    : `Send “${column.title}” to ${preview?.short || label}`;
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={requestClose}>
      <div className="rounded-card w-full max-w-2xl mx-4 max-h-[90vh] overflow-hidden flex flex-col"
        style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
        onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label={title}>
        <div className="px-5 pt-5 pb-3 flex items-start justify-between gap-3">
          <div>
            <h3 className="font-serif text-[20px] leading-tight" style={{ color: 'var(--text-dark)' }}>{title}</h3>
            <p className="text-[12px] mt-0.5" style={{ color: 'var(--text-light)' }}>
              {stage === 'choose' ? 'Choose it once for this class. Lulia uses the class list it already has.'
                : stage === 'setup' || stage === 'pairs' ? 'Only needed for the student IDs a file matches on. Lulia pairs it with this class and remembers it.'
                : 'Approved and typed scores only. Nothing here goes to an AI model.'}
            </p>
          </div>
          <button type="button" onClick={requestClose} aria-label="Close" style={{ color: 'var(--text-light)' }}><X className="w-5 h-5" /></button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 pb-4">
          {stage === 'loading' && <div className="py-10 flex justify-center"><Loader2 className="w-5 h-5 animate-spin" style={{ color: 'var(--coral)' }} /></div>}

          {stage === 'choose' && setup && (
            <label className="block text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
              Your school&apos;s gradebook
              <select value={system} onChange={(e) => setSystem(e.target.value)} className={`${input} mt-1`} style={inputStyle}>
                <option value="">Choose…</option>
                {setup.systems.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
              </select>
            </label>
          )}

          {stage === 'setup' && setup && (
            <div className="space-y-3">
              {chosen && <p className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>{chosen.list_hint}</p>}
              <label className="block text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
                Paste the student list, with IDs
                <textarea value={text} onChange={(e) => setText(e.target.value)} rows={8} spellCheck={false}
                  placeholder={'Reed, Jordan\t104233\nFlint, Maya\t104240\n…'} className={`${input} mt-1 font-mono text-[12px]`} style={inputStyle} />
              </label>
            </div>
          )}

          {stage === 'pairs' && setup && (
            <div>
              <p className="text-[12.5px] mb-2" style={{ color: 'var(--text-mid)' }}>
                {rows.filter((r) => r.student_id).length} of {rows.length} paired by name. Check each row, and pick the Lulia student for any that are blank or marked to check.
              </p>
              <table className="w-full">
                <thead><tr style={{ color: 'var(--text-light)' }}>
                  <th className={th}>#</th><th className={th}>School&apos;s list</th><th className={th}>Number</th><th className={th}>Lulia student</th>
                </tr></thead>
                <tbody>
                  {rows.map((r, i) => {
                    const used = new Set(rows.filter((o, j) => j !== i && o.student_id).map((o) => o.student_id));
                    return (
                      <tr key={i} style={{ borderTop: '1px solid var(--border)' }}>
                        <td className={td} style={{ color: 'var(--text-light)' }}>{i + 1}</td>
                        <td className={td} style={{ color: 'var(--text-dark)' }}>{r.name}</td>
                        <td className={td} style={{ color: 'var(--text-mid)' }}>{r.school_id || '–'}</td>
                        <td className={td}>
                          <div className="flex items-center gap-2">
                            <select value={r.student_id || ''} aria-label={`Lulia student for ${r.name}`}
                              onChange={(e) => setRows(rows.map((o, j) => (j === i ? { ...o, student_id: e.target.value || null, how: e.target.value ? 'you' : null } : o)))}
                              className="px-2 py-1 rounded-lg text-[12.5px]" style={inputStyle}>
                              <option value="">Not in this Lulia class</option>
                              {setup.roster.map((s) => <option key={s.student_id} value={s.student_id} disabled={used.has(s.student_id)}>
                                {s.class_number}. {s.name}</option>)}
                            </select>
                            {r.how === 'same' && <Check className="w-4 h-4" style={{ color: 'var(--sage)' }} aria-label="Same name" />}
                            {r.how === 'close' && <span className="text-[11px] font-bold" style={{ color: '#B7791F' }}>Check this</span>}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {(() => {
                const paired = new Set(rows.map((r) => r.student_id).filter(Boolean));
                const left = setup.roster.filter((s) => !paired.has(s.student_id));
                return left.length ? <p className="text-[12px] mt-3" style={{ color: 'var(--text-mid)' }}>
                  Not on the school&apos;s list: {left.map((s) => s.name).join(', ')}. Their scores will not be sent.</p> : null;
              })()}
            </div>
          )}

          {stage === 'fill' && filled && (
            <div>
              <p className="text-[13px] mb-1" style={{ color: 'var(--text-dark)' }}>
                Lulia will write <b>{filled.report.filled}</b> {filled.report.filled === 1 ? 'score' : 'scores'} into
                the <b>{filled.report.score_column}</b> column of {filled.file.name}.
                {filled.report.no_score ? ` ${filled.report.no_score} ${filled.report.no_score === 1 ? 'student has' : 'students have'} no score to send yet.` : ''}
              </p>
              {filled.report.unknown.length > 0 && <p className="text-[12.5px] mb-2" style={{ color: '#B7791F' }}>
                Not matched, so left as they are: {filled.report.unknown.join(', ')}. Pasting your school list once pairs them.</p>}
              <p className="text-[12px] mb-2" style={{ color: 'var(--text-mid)' }}>Everything else in the file stays as {label} wrote it.</p>
              <Lines rows={filled.report.lines} />
            </div>
          )}

          {stage === 'send' && preview && setup && (
            <div>
              <div className="flex flex-wrap items-center gap-2 mb-2">
                <label className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }} htmlFor="school-system">Gradebook</label>
                <select id="school-system" value={preview.system} onChange={(e) => changeSystem(e.target.value)}
                  className="px-2 py-1 rounded-lg text-[12.5px]" style={inputStyle}>
                  {setup.systems.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
                </select>
              </div>
              <p className="text-[12px] mb-2" style={{ color: 'var(--text-light)' }}>
                {preview.list === 'school' ? 'Using the student list you pasted from your school.' : 'Using this class\'s list from Lulia, by last name.'}
                {preview.file && !needsIds && <>{' '}<button type="button" onClick={() => { setText(''); setStage('setup'); }} className="font-bold underline"
                  style={{ color: 'var(--text-mid)' }}>{preview.numbers ? 'Paste the list again' : 'Add student IDs'}</button></>}
              </p>
              {needsIds && (
                <div className="rounded-xl p-3 mb-3 text-[12.5px]" style={{ background: 'white', border: '2px solid var(--coral)', color: 'var(--text-mid)' }}>
                  {preview.short} matches imported scores by student ID, not by name. Add this class&apos;s IDs once, and Lulia makes
                  the file for every column after that.
                </div>
              )}
              <p className="text-[13px] mb-1" style={{ color: 'var(--text-dark)' }}>
                <b>{preview.sending}</b> {preview.sending === 1 ? 'score' : 'scores'}
                {preview.column.possible ? <> out of {preview.column.possible} points</> : null}
                {preview.without ? <>; {preview.without} {preview.without === 1 ? 'line gets' : 'lines get'} nothing (the reason is beside each)</> : null}.
                {preview.column.possible ? <> Give the assignment in {preview.short} the same points.</> : null}
              </p>
              {preview.file && preview.numbers && preview.no_number > 0 && <p className="text-[12.5px] mb-1" style={{ color: '#B7791F' }}>
                {preview.no_number} {preview.no_number === 1 ? 'student has' : 'students have'} no school number, so a file Lulia makes
                leaves them out. Paste a list that shows the numbers{preview.own_file ? `, or fill the file ${preview.short} gives you` : ''}.</p>}
              {preview.last_sent && (
                <p className="text-[12px] mb-2" style={{ color: preview.last_sent.changed ? '#B7791F' : 'var(--text-light)' }}>
                  Last sent {when(preview.last_sent.at)} ({preview.last_sent.route === 'file' ? 'as a file' : 'copied'}).
                  {preview.last_sent.changed ? ` ${preview.last_sent.changed} ${preview.last_sent.changed === 1 ? 'score has' : 'scores have'} changed since.` : ' Nothing has changed since.'}
                </p>
              )}
              {preview.bookmark && (readerEnabled ? (
                <div className="my-3 rounded-xl bg-[var(--cream)] p-3 text-sm">
                  <p className="font-bold">{preview.class?.name} · {preview.column.title}</p>
                  <p className="mt-1">
                    Choose <strong>Copy for Reader</strong>. Open this assignment in OptionC, click Lulia Reader,
                    choose <strong>Fill grades</strong> and paste your scores with Ctrl+V or ⌘V. Review the class and assignment, then select any existing scores you want
                    to replace. Only you press <strong>Save Grades</strong> in OptionC.
                  </p>
                  <details className="mt-2">
                    <summary className="cursor-pointer font-bold underline">Use the Lulia bookmark instead</summary>
                    <BookmarkSteps short={preview.short} readerEnabled />
                  </details>
                </div>
              ) : <BookmarkSteps short={preview.short} />)}
              {!preview.file && <p className="text-[12.5px] mb-2 font-bold" style={{ color: 'var(--text-dark)' }}>
                {preview.bookmark ? 'Or type' : 'Type'} these down the column in {preview.short}, in this order.</p>}
              <Lines rows={preview.rows} />
              {!preview.bookmark && preview.tips?.length > 0 && (
                <div className="rounded-xl p-3 text-[12.5px]" style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
                  <p className="font-extrabold mb-1" style={{ color: 'var(--text-dark)' }}>In {preview.short}</p>
                  <ol className="list-decimal ml-5 space-y-0.5">{preview.tips.map((t) => <li key={t}>{t}</li>)}</ol>
                </div>
              )}
            </div>
          )}
          {error && <p className="text-[12.5px] mt-2" style={{ color: 'var(--red)' }}>{error}</p>}
        </div>

        <div className="px-5 py-4 flex flex-wrap items-center gap-2" style={{ borderTop: '1px solid var(--border)' }}>
          {stage === 'setup' && <>
            <button type="button" disabled={busy || !text.trim()} onClick={readList} className={primary}>{busy ? 'Reading…' : 'Read the list'}</button>
            {preview && <button type="button" onClick={() => setStage('send')} className={pill} style={quiet}>Back</button>}
          </>}
          {stage === 'pairs' && <>
            <button type="button" disabled={busy} onClick={savePairs} className={primary}>{busy ? 'Saving…' : 'Save these pairs'}</button>
            <button type="button" onClick={() => setStage(preview ? 'send' : 'choose')} className={pill} style={quiet}>Back</button>
          </>}
          {stage === 'fill' && filled && <>
            <button type="button" disabled={busy || !filled.report.filled} onClick={downloadFilled} className={primary}>
              {/\.xlsx$/i.test(filled.file.name)
                ? <ExportIcon product="xlsx" size={16} onColor />
                : <Download className="w-4 h-4" />} Download the filled file</button>
            <button type="button" onClick={() => setStage('send')} className={pill} style={quiet}>Back</button>
          </>}
          {stage === 'choose' && <button type="button" disabled={busy || !system} onClick={() => changeSystem(system)} className={primary}>
            {busy ? 'Saving…' : 'Continue'}</button>}
          {stage === 'send' && preview && <>
            {preview.own_file && ownFile(true)}
            {needsIds && <button type="button" onClick={() => { setText(''); setStage('setup'); }} className={primary}>Add student IDs</button>}
            {preview.file && preview.numbers && <button type="button" disabled={busy || !preview.sending} onClick={downloadMade}
              className={preview.own_file ? pill : primary} style={preview.own_file ? quiet : undefined}>
              <Download className="w-4 h-4" /> {preview.own_file ? 'Or download a file Lulia makes' : `Download the file for ${preview.short}`}</button>}
            {preview.bookmark && <button type="button" disabled={busy || !preview.sending} onClick={copyForBookmark} className={primary}>
              <ClipboardCopy className="w-4 h-4" /> {readerEnabled ? 'Copy for Reader' : 'Copy for the bookmark'}</button>}
            <button type="button" disabled={busy || !preview.sending} onClick={copy} className={pill} style={quiet}
              title="For a spreadsheet. Most gradebook pages put a pasted column into one box.">
              <ClipboardCopy className="w-4 h-4" /> Copy for a spreadsheet</button>
          </>}
          {busy && <Loader2 className="w-4 h-4 animate-spin" style={{ color: 'var(--text-light)' }} />}
          <div className="flex-1" />
          <button type="button" onClick={requestClose} className="text-[13px] font-bold" style={{ color: 'var(--text-mid)' }}>Close</button>
        </div>
        {guard}
      </div>
    </div>
  );
}
