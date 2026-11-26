'use client';
// One student's page in the gradebook: overall, each kind of work, missing work, the
// standards they were marked down on most, and every paper. It prints as a report for
// a conference. Read from the gradebook the page already has: no request, no model.
import Link from 'next/link';
import { Printer, X } from 'lucide-react';
import { CATEGORY_LABELS, CATEGORY_ORDER, LEVELS, cellText, shortDate, weakestStandards } from '@/lib/gradebook.mjs';
import Overall from './Overall';

const label = 'text-[10.5px] font-extrabold uppercase tracking-wider mt-4 mb-1.5';
const row = 'flex items-center justify-between gap-3 text-[12.5px] py-1.5';

export default function StudentPanel({ classId, className, student, data, onClose }) {
  const columns = data.columns.filter((c) => !c.hidden);
  const missing = columns.filter((c) => student.missing.includes(c.key));
  const weakest = weakestStandards(data.standards?.cells?.[student.student_id]);
  const papers = columns.filter((c) => ['approved', 'ready', 'needs_you', 'typed', 'excused'].includes(student.cells[c.key]?.state));
  const categories = CATEGORY_ORDER.filter((c) => columns.some((col) => col.category === c && col.counts));

  return (
    <>
      <style>{`@media print {
        body * { visibility: hidden !important; }
        .gb-report, .gb-report * { visibility: visible !important; }
        .gb-report { position: absolute !important; inset: 0 auto auto 0 !important; width: 100% !important; box-shadow: none !important; border: none !important; overflow: visible !important; max-height: none !important; }
        .gb-noprint { display: none !important; }
      }`}</style>
      <div className="fixed inset-0 z-40 gb-noprint" style={{ background: 'rgba(60,40,20,0.12)' }} onClick={onClose} />
      <aside className="gb-report fixed top-0 right-0 bottom-0 z-50 w-full max-w-[420px] overflow-y-auto px-6 py-5"
        style={{ background: 'white', borderLeft: '1px solid var(--border)', boxShadow: '-12px 0 36px rgba(60,40,20,.12)' }}
        role="dialog" aria-label={student.name}>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="text-[12px] font-extrabold" style={{ color: 'var(--text-light)' }}>
              {student.class_number != null ? `#${student.class_number} · ` : ''}{className}
            </div>
            <h2 className="font-serif text-[26px] leading-tight" style={{ color: 'var(--text-dark)' }}>{student.name}</h2>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="gb-noprint p-1" style={{ color: 'var(--text-light)' }}><X className="w-5 h-5" /></button>
        </div>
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
            return cell.submission_id ? (
              <Link key={c.key} href={`/grades/${cell.submission_id}`} className={`${row} hover:underline`} style={{ borderTop: '1px solid #F1E8DC' }}>{text}</Link>
            ) : <div key={c.key} className={row} style={{ borderTop: '1px solid #F1E8DC' }}>{text}</div>;
          })}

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
          Student report prints this page for a conference. Only approved papers and your own scores count; names never go to the AI.
        </p>
      </aside>
    </>
  );
}
