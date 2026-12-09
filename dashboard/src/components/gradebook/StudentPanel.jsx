'use client';
// One student's page in the gradebook: overall, each kind of work, missing work, the
// standards they were marked down on most, every paper with what the student had trouble
// with on it, and the report comment. It prints as a report for a conference; the trouble
// notes are for the teacher and never print. The notes are written by code; Lulia drafts a
// comment only when the teacher asks, without the student's name.
import { useEffect, useState } from 'react';
import { useCloseGuard } from '@/components/CloseGuard';
import Link from 'next/link';
import { Printer, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { CATEGORY_LABELS, CATEGORY_ORDER, LEVELS, cellText, shortDate, weakestStandards } from '@/lib/gradebook.mjs';
import { TroubleNote } from './GradebookModals';
import Overall from './Overall';
import StudentComment from './StudentComment';

const label = 'text-[10.5px] font-extrabold uppercase tracking-wider mt-4 mb-1.5';
const row = 'flex items-center justify-between gap-3 text-[12.5px] py-1.5';

export default function StudentPanel({ classId, className, student, data, onClose }) {
  const columns = data.columns.filter((c) => !c.hidden);
  const missing = columns.filter((c) => student.missing.includes(c.key));
  const weakest = weakestStandards(data.standards?.cells?.[student.student_id]);
  const papers = columns.filter((c) => ['approved', 'ready', 'needs_you', 'typed', 'excused'].includes(student.cells[c.key]?.state));
  const categories = CATEGORY_ORDER.filter((c) => columns.some((col) => col.category === c && col.counts));
  const termId = data.term?.term_id || 'all';
  const [report, setReport] = useState(null);
  const [commentUnsaved, setCommentUnsaved] = useState(false);
  const { requestClose, guard } = useCloseGuard(commentUnsaved, onClose, { what: 'your comment' });

  useEffect(() => {
    let live = true;
    setReport(null);
    apiFetch(`/api/v1/gradebook/classes/${classId}/students/${student.student_id}/report?term_id=${termId}`)
      .then((r) => { if (live) setReport(r); }).catch(() => { if (live) setReport({ notes: {}, comment: null, suggest_comments: false }); });
    return () => { live = false; };
  }, [classId, student.student_id, termId]);

  return (
    <>
      <style>{`@media print {
        body * { visibility: hidden !important; }
        .gb-report, .gb-report * { visibility: visible !important; }
        .gb-report { position: absolute !important; inset: 0 auto auto 0 !important; width: 100% !important; box-shadow: none !important; border: none !important; overflow: visible !important; max-height: none !important; }
        .gb-noprint { display: none !important; }
      }`}</style>
      <div className="fixed inset-0 z-40 gb-noprint" style={{ background: 'rgba(60,40,20,0.12)' }} onClick={requestClose} />
      {/* With Lulia's sidebar docked on the right, the panel opens beside it instead of underneath it. */}
      <aside className="gb-report fixed top-0 bottom-0 z-50 w-full max-w-[420px] overflow-y-auto px-6 py-5"
        style={{ right: 'var(--lulia-dock, 0px)', background: 'white', borderLeft: '1px solid var(--border)', boxShadow: '-12px 0 36px rgba(60,40,20,.12)' }}
        role="dialog" aria-label={student.name}>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="text-[12px] font-extrabold" style={{ color: 'var(--text-light)' }}>
              {student.class_number != null ? `#${student.class_number} · ` : ''}{className}
            </div>
            <h2 className="font-serif text-[26px] leading-tight" style={{ color: 'var(--text-dark)' }}>{student.name}</h2>
          </div>
          <button type="button" onClick={requestClose} aria-label="Close" className="gb-noprint p-1" style={{ color: 'var(--text-light)' }}><X className="w-5 h-5" /></button>
        </div>
        {guard}
        <div className="flex items-center gap-2 mt-1.5">
          <Overall value={student.overall} />
          <span className="text-[12px]" style={{ color: 'var(--text-mid)' }}>
            {data.term ? data.term.name : 'All year'}{missing.length ? ` · ${missing.length} missing` : ''}
          </span>
        </div>

        {categories.length > 0 && (
          <>
            <div className={label} style={{ color: 'var(--text-light)' }}>By kind of work</div>
            {categories.map((c) => {
              const v = student.by_category?.[c];
              return (
                <div key={c} className="flex items-center gap-2 text-[12px] my-1.5">
                  <span className="w-[96px] font-bold" style={{ color: 'var(--text-mid)' }}>{CATEGORY_LABELS[c]}</span>
                  <span className="flex-1 h-[9px] rounded-md overflow-hidden" style={{ background: '#F1E8DC' }}>
                    {v != null && <span className="block h-full" style={{ width: `${Math.min(100, v)}%`, background: v < 70 ? 'var(--coral)' : 'var(--sage)' }} />}
                  </span>
                  <span className="w-[44px] text-right font-extrabold" style={{ color: v == null ? 'var(--text-light)' : 'var(--text-dark)' }}>
                    {v == null ? '–' : `${Math.round(v)}%`}
                  </span>
                </div>
              );
            })}
          </>
        )}

        {missing.length > 0 && (
          <>
            <div className={label} style={{ color: 'var(--text-light)' }}>Missing</div>
            {missing.map((c) => (
              <div key={c.key} className={row} style={{ borderTop: '1px solid #F1E8DC' }}>
                <span style={{ color: 'var(--text-dark)' }}>{c.title} <span className="text-[11px]" style={{ color: 'var(--text-light)' }}>{shortDate(c.date)}</span></span>
                {c.kind === 'sheet' && (
                  <Link href={`/assignments/${c.assignment_id}`} className="gb-noprint text-[11.5px] font-extrabold px-2.5 py-1 rounded-lg"
                    style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' }}>Open to print</Link>
                )}
              </div>
            ))}
          </>
        )}

        {weakest.length > 0 && (
          <>
            <div className={label} style={{ color: 'var(--text-light)' }}>Marked down most on</div>
            {weakest.map((s) => (
              <div key={s.code} className={row} style={{ borderTop: '1px solid #F1E8DC' }}>
                <span className="min-w-0" style={{ color: 'var(--text-dark)' }}>
                  <b>{s.code}</b> <span style={{ color: 'var(--text-mid)' }}>{data.standards.words?.[s.code] || ''}</span>
                </span>
                <span className="whitespace-nowrap text-[11.5px] font-extrabold px-2.5 py-[3px] rounded-full"
                  style={{ background: LEVELS[s.level]?.[1], color: LEVELS[s.level]?.[2] }}>{s.wrong} of {s.total} wrong</span>
              </div>
            ))}
          </>
        )}

        <div className={label} style={{ color: 'var(--text-light)' }}>Papers and scores</div>
        {papers.length === 0 ? <p className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>Nothing yet{data.term ? ` in ${data.term.name}` : ''}.</p>
          : papers.map((c) => {
            const cell = student.cells[c.key];
            const note = cell.state === 'ready' ? 'draft' : cell.state === 'needs_you' ? 'needs you' : cell.state === 'typed' ? 'typed in' : '';
            const text = (
              <>
                <span style={{ color: 'var(--text-dark)' }}>{c.title} <span className="text-[11px]" style={{ color: 'var(--text-light)' }}>
                  {[shortDate(c.date), note].filter(Boolean).join(' · ')}</span></span>
                <b style={{ color: cell.state === 'needs_you' ? '#B7791F' : 'var(--text-dark)' }}>{cellText(cell, c)}</b>
              </>
            );
            const trouble = cell.submission_id ? report?.notes?.[cell.submission_id] : null;
            return (
              <div key={c.key} style={{ borderTop: '1px solid #F1E8DC' }}>
                {cell.submission_id
                  ? <Link href={`/grades/${cell.submission_id}`} className={`${row} hover:underline`}>{text}</Link>
                  : <div className={row}>{text}</div>}
                {trouble?.lost > 0 && <div className="gb-noprint pb-1.5 -mt-1"><TroubleNote compact trouble={trouble} /></div>}
              </div>
            );
          })}

        {report ? (
          <StudentComment heading={label} classId={classId} studentId={student.student_id} termId={termId} saved={report.comment}
            suggest={report.suggest_comments} onSaved={(comment) => setReport((r) => ({ ...r, comment }))} onUnsaved={setCommentUnsaved} />
        ) : <p className="gb-noprint text-[12px] mt-4" style={{ color: 'var(--text-light)' }}>Loading the comment…</p>}

        <div className="flex flex-wrap gap-2 mt-4 gb-noprint">
          {weakest[0] && (
            <Link href={`/create?class=${encodeURIComponent(classId)}&standard=${encodeURIComponent(weakest[0].code)}`}
              className="action-primary px-3.5 py-2 rounded-xl text-[12.5px] font-extrabold">Make practice on {weakest[0].code}</Link>
          )}
          <button type="button" onClick={() => window.print()} className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-[12.5px] font-extrabold"
            style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' }}>
            <Printer className="w-4 h-4" /> Student report
          </button>
        </div>
        <p className="gb-noprint text-[11.5px] mt-3 rounded-[10px] px-3 py-2" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>
          Student report prints this page for a conference, with your comment. What each student had trouble with stays on your screen and never prints. Only approved papers and your own scores count; names never go to the AI.
        </p>
      </aside>
    </>
  );
}
