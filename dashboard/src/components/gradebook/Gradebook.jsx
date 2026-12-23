'use client';
// The gradebook (Phase 89): one class's students against its graded work. A scanned
// paper shows here as soon as Lulia marks it (dashed, a draft) and counts once the
// teacher approves it in Review. The teacher's own scores, excuses and missing marks
// are kept here. No model call: the page only reads and shows.
import ExportPopover from '@/components/exports/ExportPopover';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { ChevronDown, Download, Eye, FileSpreadsheet, FileUp, Loader2, Pencil, Plus } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { IXL_ICON, ixlNote } from '@/lib/ixlGrid.mjs';
import { fileNote } from '@/lib/scoreFile.mjs';
import ClassFiles from '@/components/exports/ClassFiles';
import { ReaderGuideLink } from '@/components/bookmarks/ReaderSetup';
import PrintDialog from '@/components/PrintDialog';
import {
  CATEGORY_LABELS, CATEGORY_ORDER, LEVELS, cellText, columnType, isLow, reconcileClassroomCopy, shortDate,
} from '@/lib/gradebook.mjs';
import { AddGradeModal, CellPopover, ColumnMenu, SettingsModal, TermsModal } from './GradebookModals';
import SchoolSendModal from './SchoolSend';
import ClassGradesModal from './ClassGrades';
import ScoreFileImport from './ScoreFileImport';
import Overall from './Overall';
import StudentPanel from './StudentPanel';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)' };

function Seg({ value, onChange, options }) {
  return (
    <div className="inline-flex p-[3px] rounded-xl" style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
      {options.map(([id, label]) => (
        <button key={id} type="button" onClick={() => onChange(id)} aria-pressed={value === id}
          className="px-3 py-1.5 rounded-[9px] text-[12px] font-bold whitespace-nowrap"
          style={{ background: value === id ? 'var(--coral)' : 'transparent', color: value === id ? 'white' : 'var(--text-mid)' }}>
          {label}
        </button>
      ))}
    </div>
  );
}

function cellStyle(cell, column, selected) {
  const base = { minWidth: 64, height: 28 };
  const ring = selected ? { outline: '2.5px solid var(--coral)', outlineOffset: 1 } : {};
  switch (cell?.state) {
    case 'ready': return { ...base, ...ring, color: 'var(--text-light)', fontStyle: 'italic', border: '1.5px dashed #D9CBB8', background: 'white' };
    case 'needs_you': return { ...base, ...ring, color: '#B7791F', border: '1.5px solid #B7791F', background: '#FFF7E6' };
    case 'missing': return { ...base, ...ring, color: '#C2412D', background: '#F8E1DA', fontSize: 11.5, fontWeight: 800 };
    case 'slides_ready':
    case 'turned_in': return { ...base, ...ring, color: 'var(--text-mid)', border: '1.5px dashed #D9CBB8', background: 'white', fontSize: 11.5, fontWeight: 700 };
    case 'excused': return { ...base, ...ring, color: 'var(--text-light)', background: '#F3EEE6', fontSize: 11.5, fontWeight: 800 };
    case 'approved':
    case 'typed': return { ...base, ...ring, color: isLow(cell, column) ? '#C2412D' : 'var(--text-dark)' };
    default: return { ...base, ...ring, color: '#CDBFAE' };
  }
}

function Card({ label, value, children }) {
  return (
    <div className="fn-grade-stat rounded-[16px] px-4 py-3 min-w-0" style={card}>
      <div className="text-[10.5px] font-extrabold uppercase tracking-wider" style={{ color: 'var(--text-light)' }}>{label}</div>
      <div className="font-serif text-[26px] leading-tight" style={{ color: 'var(--text-dark)' }}>{value}</div>
      <div className="text-[12px] leading-snug" style={{ color: 'var(--text-mid)' }}>{children}</div>
    </div>
  );
}

/** What an import did, in one line: "Imported 2 columns: 41 scores. 1 score you typed was kept." */
function importedLine(result) {
  const cols = result?.columns || [];
  const sum = (k) => cols.reduce((n, c) => n + (c[k] || 0), 0);
  const parts = [`Imported ${cols.length} ${cols.length === 1 ? 'column' : 'columns'}: ${sum('filled')} ${sum('filled') === 1 ? 'score' : 'scores'}`];
  if (sum('missing')) parts.push(`${sum('missing')} marked missing`);
  let line = parts.join(', ') + '.';
  if (sum('kept')) line += ` ${sum('kept')} ${sum('kept') === 1 ? 'score' : 'scores'} you typed ${sum('kept') === 1 ? 'was' : 'were'} kept.`;
  return line;
}

function names(list, limit = 3) {
  if (!list.length) return '';
  return list.slice(0, limit).join(', ') + (list.length > limit ? ` and ${list.length - limit} more` : '');
}

function CountsLine({ settings, onEdit }) {
  const chip = 'text-[11px] font-extrabold px-2.5 py-[3px] rounded-full bg-white';
  const chips = settings.weighted
    ? CATEGORY_ORDER.filter((c) => Number(settings.weights[c]) > 0).map((c) => `${CATEGORY_LABELS[c]} ${Math.round(settings.weights[c])}%`)
    : ['Every point counts the same'];
  const off = settings.weighted
    ? CATEGORY_ORDER.filter((c) => !(Number(settings.weights[c]) > 0)).map((c) => CATEGORY_LABELS[c])
    : (settings.exit_tickets_count ? [] : ['Exit tickets and warm-ups']);
  return (
    <div className="flex flex-wrap items-center gap-2 text-[12px] mb-2.5" style={{ color: 'var(--text-mid)' }}>
      <span>Counts toward the grade:</span>
      {chips.map((c) => <span key={c} className={chip} style={{ border: '1px solid var(--border)' }}>{c}</span>)}
      {off.length > 0 && <span className={chip} style={{ border: '1px solid var(--border)' }}>{off.join(', ')} don&apos;t count</span>}
      <span className={chip} style={{ border: '1px solid var(--border)' }}>
        {settings.missing_counts_zero ? 'Missing counts as 0' : 'Missing doesn’t count until you enter it'}
      </span>
      <button type="button" onClick={onEdit} className="font-extrabold" style={{ color: 'var(--coral)' }}>Edit</button>
    </div>
  );
}

// The summary stays in view while the work scrolls sideways (Phase 167): the student's name, then Overall and Missing,
// each at a fixed width so the next one knows where to stop. On a phone only the name stays, or nothing else would fit.
const NAME_COL = 'sticky left-0 sm:w-[200px] sm:min-w-[200px] sm:max-w-[200px]';
const OVERALL_COL = 'sm:sticky sm:left-[200px] sm:w-[84px] sm:min-w-[84px]';
const MISSING_COL = 'sm:sticky sm:left-[284px] sm:w-[96px] sm:min-w-[96px]';
const RAIL_EDGE = '1px 0 0 var(--border)';      // the line where the frozen part ends

function StudentName({ s, onStudent }) {
  return (
    <span className="flex items-center min-w-0">
      <span className="flex-shrink-0 inline-block w-[22px] mr-1.5 text-right text-[12px] font-bold" style={{ color: 'var(--text-light)' }}>{s.class_number ?? ''}</span>
      <button type="button" onClick={() => onStudent(s.student_id)} title={s.name}
        className="min-w-0 truncate font-bold text-left hover:underline" style={{ color: 'var(--text-dark)' }}>
        {s.name}{s.former ? <span className="ml-1 text-[11px] font-semibold" style={{ color: 'var(--text-light)' }}>(left)</span> : null}
      </button>
    </span>
  );
}

function AssignmentGrid({ data, columns, students, mode, selected, onCell, onColumn, onStudent }) {
  return (
    <table className={`${columns.length ? 'w-full' : 'w-auto'} text-[13px] border-collapse`}>
      <thead>
        <tr style={{ background: 'var(--cream)' }}>
          <th className={`${NAME_COL} z-[2] text-left pl-9 pr-2 py-2.5 align-bottom text-[12px] font-extrabold min-w-[180px]`}
            style={{ background: 'var(--cream)', color: 'var(--text-dark)' }}>Student</th>
          <th className={`${OVERALL_COL} z-[2] text-left px-2 py-2.5 align-bottom text-[12px] font-extrabold`}
            style={{ background: 'var(--cream)', color: 'var(--text-dark)' }}>Overall</th>
          <th className={`${MISSING_COL} z-[2] text-left px-2 py-2.5 align-bottom text-[12px] font-extrabold`}
            style={{ background: 'var(--cream)', color: 'var(--text-dark)', boxShadow: RAIL_EDGE }}>Missing</th>
          {columns.map((c) => {
            const [label, colour] = columnType(c);
            return (
              <th key={c.key} className="text-left align-bottom px-2 py-2.5 min-w-[112px] max-w-[150px]"
                style={{ opacity: c.hidden || !c.counts ? 0.72 : 1 }}>
                <button type="button" onClick={(e) => onColumn(c, e.currentTarget.getBoundingClientRect())}
                  className="group text-left w-full" title="Change points possible and other column settings">
                  {c.source?.provider === 'ixl' && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={IXL_ICON} alt="IXL" width={14} height={14} className="inline-block mr-1 mb-1 align-middle" />
                  )}
                  {c.source?.provider === 'file' && (
                    <FileSpreadsheet className="inline-block w-3.5 h-3.5 mr-1 mb-1 align-middle" style={{ color: 'var(--text-mid)' }}
                      aria-label={c.source.site ? `Imported from ${c.source.site}` : 'Imported from a file'} />
                  )}
                  <span className="inline-block text-[9.5px] font-extrabold uppercase tracking-wider px-1.5 py-px rounded-[5px] mb-1 text-white"
                    style={{ background: colour }}>{label}</span>
                  <span className="block text-[12px] font-extrabold leading-tight line-clamp-2" style={{ color: 'var(--text-dark)' }}>{c.title}</span>
                  <span className="flex items-center gap-1 text-[10.5px] font-semibold mt-0.5" style={{ color: 'var(--text-light)' }}>
                    {[shortDate(c.date), c.possible ? `${c.possible} pts` : 'Set points'].filter(Boolean).join(' · ')}
                    <Pencil className="h-3 w-3 shrink-0 group-hover:text-[var(--coral)]" aria-hidden />
                  </span>
                  <span className="block text-[11px] font-extrabold mt-1" style={{ color: 'var(--text-mid)' }}>
                    {c.hidden ? 'Hidden' : !c.counts ? 'Doesn’t count'
                      : c.average != null ? `${Math.round(c.average)}% average` : c.waiting ? 'Waiting for you'
                        : c.to_grade ? `${c.to_grade} to grade` : '–'}
                  </span>
                </button>
              </th>
            );
          })}
        </tr>
      </thead>
      <tbody>
        {students.map((s) => (
          <tr key={s.student_id} style={{ borderTop: '1px solid #F1E8DC' }}>
            <td className={`${NAME_COL} z-[1] px-2 py-1.5 whitespace-nowrap`} style={{ background: 'var(--warm-card)' }}>
              <StudentName s={s} onStudent={onStudent} />
            </td>
            <td className={`${OVERALL_COL} z-[1] px-2`} style={{ background: 'var(--warm-card)' }}><Overall value={s.overall} /></td>
            <td className={`${MISSING_COL} z-[1] px-2 text-[12px] font-extrabold whitespace-nowrap`}
              style={{ background: 'var(--warm-card)', color: '#C2412D', boxShadow: RAIL_EDGE }}>
              {s.missing.length ? `${s.missing.length} missing` : ''}
            </td>
            {columns.map((c) => {
              const cell = s.cells[c.key];
              const isSel = selected && selected.studentId === s.student_id && selected.key === c.key;
              return (
                <td key={c.key} className="px-2 py-1">
                  <button type="button" onClick={(e) => onCell(s, c, e.currentTarget.getBoundingClientRect())}
                    data-cell={`${s.student_id}|${c.key}`}
                    className="inline-flex items-center justify-center px-2 rounded-lg text-[13px] font-bold"
                    style={{ ...cellStyle(cell, c, isSel), scrollMarginTop: 80, scrollMarginBottom: 16 }}
                    title={cell?.ixl ? ixlNote(cell.ixl) : cell?.file ? fileNote(cell.file)
                      : cell?.state === 'ready' ? 'Draft: scanned, not approved yet' : cell?.state === 'needs_you' ? 'Needs you in Review' : undefined}>
                    {cellText(cell, c, mode)}
                  </button>
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function StandardsGrid({ data, students, onStudent }) {
  const { codes, cells, words } = data.standards;
  if (!codes.length) {
    return <p className="p-8 text-center text-[13px]" style={{ color: 'var(--text-mid)' }}>
      Nothing approved yet that is tagged with a standard. Approve some papers and each standard shows here.</p>;
  }
  return (
    <table className="w-full text-[13px] border-collapse">
      <thead>
        <tr style={{ background: 'var(--cream)' }}>
          <th className={`${NAME_COL} z-[2] text-left pl-9 pr-2 py-2.5 align-bottom text-[12px] font-extrabold min-w-[180px]`}
            style={{ background: 'var(--cream)', color: 'var(--text-dark)' }}>Student</th>
          <th className={`${OVERALL_COL} z-[2] text-left px-2 py-2.5 align-bottom text-[12px] font-extrabold`}
            style={{ background: 'var(--cream)', color: 'var(--text-dark)', boxShadow: RAIL_EDGE }}>Overall</th>
          {codes.map((code) => (
            <th key={code} className="text-left align-bottom px-2 py-2.5 min-w-[120px] max-w-[170px]">
              <span className="block text-[12.5px] font-extrabold" style={{ color: 'var(--text-dark)' }}>{code}</span>
              <span className="block text-[10.5px] font-semibold leading-tight line-clamp-2" style={{ color: 'var(--text-mid)' }}>{words[code] || ''}</span>
              {data.standards.class[code] != null && (
                <span className="block text-[11px] font-extrabold mt-1" style={{ color: 'var(--text-mid)' }}>Class {Math.round(data.standards.class[code])}%</span>
              )}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {students.map((s) => (
          <tr key={s.student_id} style={{ borderTop: '1px solid #F1E8DC' }}>
            <td className={`${NAME_COL} z-[1] px-2 py-1.5 whitespace-nowrap`} style={{ background: 'var(--warm-card)' }}>
              <StudentName s={s} onStudent={onStudent} />
            </td>
            <td className={`${OVERALL_COL} z-[1] px-2`} style={{ background: 'var(--warm-card)', boxShadow: RAIL_EDGE }}><Overall value={s.overall} /></td>
            {codes.map((code) => {
              const c = (cells[s.student_id] || {})[code];
              const lv = c && LEVELS[c.level];
              return (
                <td key={code} className="px-2 py-1">
                  {lv ? (
                    <span className="inline-flex items-center justify-center min-w-[96px] h-[26px] rounded-full text-[11.5px] font-extrabold"
                      title={`${c.correct} of ${c.total} questions right`} style={{ background: lv[1], color: lv[2] }}>{lv[0]}</span>
                  ) : <span className="text-[11.5px] font-bold" style={{ color: '#CDBFAE' }}>Not checked</span>}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function Gradebook({ classId, className, onReview }) {
  const [termId, setTermId] = useState(null);
  const [view, setView] = useState('assign');
  const [mode, setMode] = useState('points');
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const [modal, setModal] = useState(null);
  const [pop, setPop] = useState(null);
  const [colMenu, setColMenu] = useState(null);
  const [studentId, setStudentId] = useState(null);
  const [showHidden, setShowHidden] = useState(false);
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const [toast, setToast] = useState(null);
  const [printFor, setPrintFor] = useState(null);     // a copy of one sheet for one student (Phase 151)

  const request = useRef(0);
  const load = useCallback(async ({ quiet = false } = {}) => {
    if (!classId) return;
    const id = ++request.current;
    if (!quiet) { setLoading(true); setError(null); }
    try {
      const result = await apiFetch(`/api/v1/gradebook/classes/${classId}${termId ? `?term_id=${termId}` : ''}`);
      if (id === request.current) setData(result);
    } catch {
      if (id !== request.current) return;
      if (quiet) setToast('Couldn’t refresh averages. Reopen Grades to check them.');
      else setError('The gradebook could not be loaded. Try again in a moment.');
    } finally {
      if (id === request.current) setLoading(false);
    }
  }, [classId, termId]);

  useEffect(() => { setData(null); setPop(null); setStudentId(null); setPrintFor(null); }, [classId]);
  useEffect(() => {
    load();
    return () => { request.current += 1; };
  }, [load]);
  useEffect(() => { if (!toast) return undefined; const t = setTimeout(() => setToast(null), 3500); return () => clearTimeout(t); }, [toast]);

  const columns = useMemo(() => (data ? data.columns.filter((c) => showHidden || !c.hidden) : []), [data, showHidden]);
  const hiddenCount = data ? data.columns.filter((c) => c.hidden).length : 0;
  const students = useMemo(() => {
    if (!data) return [];
    // Keep a newly resolved row in place until the teacher leaves the open score box.
    return onlyMissing ? data.students.filter((s) => s.missing.length || s.student_id === pop?.studentId) : data.students;
  }, [data, onlyMissing, pop?.studentId]);

  if (!classId) {
    return <div className="rounded-card p-10 text-center text-[13.5px]" style={{ ...card, color: 'var(--text-mid)' }}>
      Choose a class in the tabs at the top to see its gradebook.</div>;
  }
  if (error) return <p className="text-[13px]" style={{ color: 'var(--red)' }}>{error}</p>;
  if (!data) return <div className="py-12 flex justify-center"><Loader2 className="w-5 h-5 animate-spin" style={{ color: 'var(--coral)' }} /></div>;

  const { summary, settings } = data;
  const waiting = (summary.waiting?.ready || 0) + (summary.waiting?.needs_you || 0);
  const termValue = data.term ? data.term.term_id : 'all';
  const weakest = data.standards?.weakest;
  const student = studentId ? data.students.find((s) => s.student_id === studentId) : null;
  const popStudent = pop ? data.students.find((s) => s.student_id === pop.studentId) : null;
  const popColumn = pop ? data.columns.find((c) => c.key === pop.key) : null;

  function onCopy(copy) {
    const target = { classId, studentId: pop.studentId, key: pop.key, assignmentId: popColumn.assignment_id };
    const next = reconcileClassroomCopy(data, target, copy);
    if (next === data) return;
    setData(current => current === data ? next : reconcileClassroomCopy(current, target, copy));
    // If Missing counts as zero, the server must recalculate weighted averages.
    // Leave the popover mounted and keep the teacher's input if the refresh fails.
    if (settings.missing_counts_zero) load({ quiet: true });
  }

  function openCell(s, c, rect) { setColMenu(null); setPop({ studentId: s.student_id, key: c.key, rect }); }
  const popIndex = pop ? students.findIndex((s) => s.student_id === pop.studentId) : -1;
  // The next student's own cell, brought into view, so the popover sits on it all the way down the class.
  function cellRect(studentId, key) {
    const el = document.querySelector(`[data-cell="${CSS.escape(`${studentId}|${key}`)}"]`);
    if (!el) return null;
    el.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' });
    return el.getBoundingClientRect();
  }
  function nextCell() {
    if (!pop) return;
    const next = students[popIndex + 1];
    if (!next) { setPop(null); return; }
    const shifted = pop.rect ? { ...pop.rect, top: pop.rect.top + 37, bottom: pop.rect.bottom + 37, left: pop.rect.left } : null;
    // A resolved row drops out of the Missing filter when we leave it. Its
    // successor will occupy this row's position after React updates the table.
    const anchor = onlyMissing && !popStudent.missing.length ? pop.studentId : next.student_id;
    setPop({ studentId: next.student_id, key: pop.key, rect: cellRect(anchor, pop.key) || shifted });
  }

  return (
    <div className="relative">
      {/* Toolbar */}
      <div className="fn-grid-tools flex flex-wrap items-center gap-2.5 mb-3">
        <Seg value={view} onChange={setView} options={[['assign', 'By assignment'], ['std', 'By standard']]} />
        {view === 'assign' && <Seg value={mode} onChange={setMode} options={[['points', 'Points'], ['percent', 'Percent']]} />}
        <label className="sr-only" htmlFor="gb-term">Term</label>
        <select id="gb-term" value={termValue}
          onChange={(e) => (e.target.value === '__setup' ? setModal({ type: 'terms' }) : setTermId(e.target.value))}
          className="px-3 py-2 rounded-xl text-[12px] font-bold bg-white" style={{ border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
          {data.terms.map((t) => <option key={t.term_id} value={t.term_id}>{t.name}</option>)}
          <option value="all">All year</option>
          <option value="__setup">{data.terms.length ? 'Change terms…' : 'Set up quarters…'}</option>
        </select>
        {loading && <Loader2 className="w-4 h-4 animate-spin" style={{ color: 'var(--text-light)' }} />}
        <div className="flex-1" />
        {hiddenCount > 0 && (
          <button type="button" onClick={() => setShowHidden(!showHidden)} className="flex items-center gap-1 text-[12px] font-bold"
            style={{ color: 'var(--text-mid)' }}>
            <Eye className="w-3.5 h-3.5" /> {showHidden ? 'Hide hidden columns' : `${hiddenCount} hidden`}
          </button>
        )}
        <button type="button" onClick={() => setModal({ type: 'add' })}
          className="flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-extrabold"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' }}>
          <Plus className="w-3.5 h-3.5" /> Add a grade
        </button>
        <Link href={`/grades/ixl?class=${encodeURIComponent(classId)}`}
          className="flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-extrabold"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={IXL_ICON} alt="" width={14} height={14} /> Add from IXL
        </Link>
        <button type="button" onClick={() => setModal({ type: 'file' })}
          className="flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-extrabold"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' }}>
          <FileUp className="w-3.5 h-3.5" /> Import scores
        </button>
        <ReaderGuideLink />
        <div className="relative">
          <button type="button" onClick={() => setExportOpen(!exportOpen)} aria-expanded={exportOpen}
            className="flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-extrabold"
            style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' }}>
            <Download className="w-3.5 h-3.5" /> Export <ChevronDown className="w-3.5 h-3.5" />
          </button>
          {exportOpen && (
            <ExportPopover className="mt-2 z-30 rounded-2xl p-3 w-[340px]"
              style={{ ...card, background: 'white', boxShadow: '0 12px 36px rgba(60,40,20,.18)' }}>
              <p className="text-[12px] mb-2" style={{ color: 'var(--text-mid)' }}>
                The whole year&apos;s counted grades: approved papers and the scores you typed. It opens in Excel or Google Sheets.
              </p>
              <ClassFiles classId={classId} className={className || data.class.name} sheet="gradebook" primary={false} />
              <div className="mt-3 pt-3" style={{ borderTop: '1px solid #F1E8DC' }}>
                <p className="text-[12px] font-extrabold" style={{ color: 'var(--text-dark)' }}>Missing work</p>
                <p className="text-[12px] mb-2" style={{ color: 'var(--text-mid)' }}>
                  Each student and the work they&apos;re missing{data.term ? ` in ${data.term.name}` : ' this year'}: one row a missing assignment, and a tab with each student&apos;s list.
                </p>
                <ClassFiles classId={classId} className={className || data.class.name} sheet="missing" primary={false}
                  termId={termValue} termName={data.term?.name || null} />
              </div>
            </ExportPopover>
          )}
        </div>
      </div>

      {/* Cards */}
      <div className="fn-grade-summary grid grid-cols-2 lg:grid-cols-4 gap-3 mb-3">
        <Card label="Class average" value={summary.class_average != null ? `${Math.round(summary.class_average)}%` : '–'}>
          {data.term ? `${data.term.name}, approved work` : 'All year, approved work'}
        </Card>
        <Card label="Waiting for you" value={`${waiting} ${waiting === 1 ? 'paper' : 'papers'}`}>
          {waiting ? <>{summary.waiting.ready} ready, {summary.waiting.needs_you} need you
            {onReview && <> · <button type="button" onClick={onReview} className="font-extrabold" style={{ color: 'var(--coral)' }}>Review ›</button></>}</>
            : 'Nothing to approve.'}
        </Card>
        <Card label="Missing" value={`${summary.missing} ${summary.missing === 1 ? 'paper' : 'papers'}`}>
          {summary.missing ? <>{names(summary.missing_students)} · <button type="button" onClick={() => setOnlyMissing(!onlyMissing)}
            className="font-extrabold" style={{ color: 'var(--coral)' }}>{onlyMissing ? 'Show everyone' : 'Show only them'} ›</button>
            {' · '}<button type="button" onClick={() => setExportOpen(true)} className="font-extrabold" style={{ color: 'var(--coral)' }}>
              Get the list ›</button></>
            : 'No missing work.'}
        </Card>
        <Card label="Under 70%" value={`${summary.under.length} ${summary.under.length === 1 ? 'student' : 'students'}`}>
          {weakest ? `Weakest: ${weakest.code} (${Math.round(weakest.percent)}%)` : summary.under.length ? names(summary.under) : 'Nobody yet.'}
        </Card>
      </div>

      {view === 'assign' ? <CountsLine settings={settings} onEdit={() => setModal({ type: 'settings' })} />
        : <div className="flex flex-wrap items-center gap-2 text-[12px] mb-2.5" style={{ color: 'var(--text-mid)' }}>
            Each standard from approved questions tagged with it:
            {Object.entries({ got: 'Got it 80%+', near: 'Getting there 60–79%', not: 'Not yet under 60%' }).map(([k, label]) => (
              <span key={k} className="text-[11px] font-extrabold px-2.5 py-[3px] rounded-full" style={{ background: LEVELS[k][1], color: LEVELS[k][2] }}>{label}</span>
            ))}
          </div>}

      {/* Grid */}
      {view === 'assign' && data.columns.length === 0 && students.length > 0 && (
        <div className="mb-2.5 flex flex-wrap items-center gap-3 rounded-xl px-4 py-2.5 text-[13px]"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
          <span className="flex-1 min-w-[240px]">
            No graded work yet{data.term ? ` in ${data.term.name}` : ''}. Print a sheet for this class and scan the stack, and each paper lands here. For work you grade by hand, add a grade and type the scores. For online scores, use Lulia Reader on a supported report or import a file.
          </span>
          <button type="button" onClick={() => setModal({ type: 'add' })} className="action-primary px-3 py-1.5 rounded-xl text-[12px] font-extrabold">
            Add a grade
          </button>
          <button type="button" onClick={() => setModal({ type: 'file' })} className="px-3 py-1.5 rounded-xl text-[12px] font-extrabold"
            style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--coral)' }}>
            Import scores from a file
          </button>
        </div>
      )}
      <div className="fn-grade-grid rounded-[18px] overflow-x-auto" style={card} role="region" aria-label="Gradebook" tabIndex={0}>
        {data.students.length === 0 ? (
          <div className="p-10 text-center text-[13.5px]" style={{ color: 'var(--text-mid)' }}>
            This class has no students yet. Add them in the{' '}
            <Link href={`/classes/${classId}`} className="font-extrabold" style={{ color: 'var(--coral)' }}>class folder&apos;s Students tab</Link>
            , or bring them in from Google Classroom, and they appear here.
          </div>
        ) : students.length === 0 ? (
          <div className="p-10 text-center text-[13.5px]" style={{ color: 'var(--text-mid)' }}>
            Nobody is missing work. <button type="button" onClick={() => setOnlyMissing(false)} className="font-extrabold"
              style={{ color: 'var(--coral)' }}>Show everyone</button>
          </div>
        ) : view === 'assign' ? (
          <AssignmentGrid data={data} columns={columns} students={students} mode={mode} selected={pop}
            onCell={openCell} onColumn={(c, rect) => { setPop(null); setColMenu({ key: c.key, rect }); }} onStudent={setStudentId} />
        ) : (
          <StandardsGrid data={data} students={students} onStudent={setStudentId} />
        )}
      </div>
      {view === 'assign' && data.columns.length > 0 && (
        <div className="flex flex-wrap gap-x-4 gap-y-1 mt-2.5 text-[11px]" style={{ color: 'var(--text-mid)' }}>
          {[['white', '1px solid var(--border)', 'Approved, counts'], ['white', '1.5px dashed #D9CBB8', 'Draft: scanned, not approved yet'],
            ['#FFF7E6', '1.5px solid #B7791F', 'Needs you in Review'], ['#F8E1DA', 'none', 'Missing'], ['#F3EEE6', 'none', 'Excused']].map(([bg, border, label]) => (
            <span key={label} className="flex items-center gap-1.5">
              <i className="inline-block w-[22px] h-[14px] rounded" style={{ background: bg, border }} />{label}
            </span>
          ))}
          <span>Newest work on the left. Click a score to change it, a name to open the student, or a column heading to edit its points or send its scores.</span>
        </div>
      )}

      {toast && (
        <div role="status" className="fn-grade-feedback fixed bottom-6 left-1/2 -translate-x-1/2 z-50 px-4 py-2.5 rounded-xl text-[13px] font-bold text-white"
          style={{ background: 'var(--text-dark)' }}>{toast}</div>
      )}

      {pop && popStudent && popColumn && data.class?.class_id === classId && (
        <CellPopover key={`${classId}|${termValue}|${pop.studentId}|${pop.key}`} classId={classId} onCopy={onCopy} student={popStudent} column={popColumn}
          cell={popStudent.cells[popColumn.key]} hasNext={popIndex >= 0 && popIndex < students.length - 1}
          rect={pop.rect} onClose={() => setPop(null)} onSaved={load} onNext={nextCell} onToast={setToast}
          onPrint={(s, c) => setPrintFor({ studentId: s.student_id, assignmentId: c.assignment_id, title: c.title })} />
      )}
      {printFor && (
        <PrintDialog assignmentId={printFor.assignmentId} title={printFor.title} defaultClassId={classId}
          defaultStudentIds={[printFor.studentId]} onClose={() => setPrintFor(null)} />
      )}
      {colMenu && (() => {
        const column = data.columns.find((c) => c.key === colMenu.key);
        return column ? <ColumnMenu classId={classId} column={column} students={data.students} rect={colMenu.rect}
          onClose={() => setColMenu(null)} onSaved={load} onToast={setToast}
          onSchool={(c) => { setColMenu(null); setModal({ type: 'school', key: c.key }); }}
          onClassEdit={(c) => { setColMenu(null); setModal({ type: 'classEdit', key: c.key }); }} /> : null;
      })()}
      {student && (
        <StudentPanel classId={classId} className={className || data.class.name} student={student} data={data}
          onClose={() => setStudentId(null)} />
      )}
      {modal?.type === 'settings' && <SettingsModal classId={classId} settings={settings} onClose={() => setModal(null)} onSaved={load} />}
      {modal?.type === 'terms' && <TermsModal terms={data.terms} onClose={() => setModal(null)}
        onSaved={() => { setModal(null); if (termId === null) load(); else setTermId(null); }} />}
      {modal?.type === 'classEdit' && (() => {
        const column = data.columns.find((c) => c.key === modal.key);
        return column ? <ClassGradesModal classId={classId} column={column} students={data.students} onClose={() => setModal(null)}
          onSaved={async (n) => { setModal(null); await load(); setToast(`Saved ${n} ${n === 1 ? 'grade' : 'grades'} for ${column.title}.`); }} /> : null;
      })()}
      {modal?.type === 'school' && (() => {
        const column = data.columns.find((c) => c.key === modal.key);
        return column ? <SchoolSendModal classId={classId} column={column} students={data.students}
          onClose={() => setModal(null)} onToast={setToast} /> : null;
      })()}
      {modal?.type === 'file' && <ScoreFileImport classId={classId} onClose={() => setModal(null)}
        onSaved={(result) => { setModal(null); load(); setToast(importedLine(result)); }} />}
      {modal?.type === 'add' && <AddGradeModal classId={classId} onClose={() => setModal(null)}
        onSaved={() => { setModal(null); load(); setToast('Added. Click a cell in the new column to type a score.'); }} />}
    </div>
  );
}
