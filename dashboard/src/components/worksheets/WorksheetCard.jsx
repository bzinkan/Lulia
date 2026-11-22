'use client';

import { Eye, FileDown, FileText, Plus, Loader2 } from 'lucide-react';
import { TYPE_COLORS } from '@/lib/worksheetLibrary';

function hasFormat(worksheet, format) {
  return (worksheet.formats || []).some(f => f.format === format);
}

export function whatsInsideLine(worksheet, { short = false } = {}) {
  const w = worksheet.whats_inside || {};
  const parts = [];
  if (w.question_count) parts.push(`${w.question_count} questions`);
  if (w.points && !short) parts.push(`${w.points} pts`);
  if (w.estimated_minutes) parts.push(`~${w.estimated_minutes} min`);
  if (!short) {
    if (w.art === 'ai_scenes') parts.push('illustrated');
    else if (w.art === 'svg') parts.push('diagrams');
  }
  return parts.join(' · ');
}

const gradeLabelOf = worksheet => (worksheet.grade_level === 'K' ? 'Kindergarten' : `Grade ${worksheet.grade_level}`);

/**
 * One library worksheet. The default layout is the library shelf card (Preview /
 * PDF / DOCX / Use). `compact` renders the small strip card used by Print & Go:
 * type badge, "questions · minutes", title, code, Preview + Use.
 */
export default function WorksheetCard({ worksheet, onPreview, onDownload, onPrint, onUse, busy, compact = false }) {
  const accent = TYPE_COLORS[worksheet.activity_type] || 'var(--teal)';
  const pdfFormat = hasFormat(worksheet, 'student_pdf') ? 'student_pdf' : hasFormat(worksheet, 'teacher_pdf') ? 'teacher_pdf' : null;
  const docx = hasFormat(worksheet, 'docx');
  const codes = (worksheet.standards || []).slice(0, 3);

  if (compact) {
    return (
      <article
        className="hover-lift flex flex-col rounded-xl overflow-hidden"
        style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', boxShadow: '0 2px 10px var(--shadow)' }}
      >
        <div className="h-1" style={{ background: accent }} />
        <div className="p-3 flex-1 flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2">
            <span
              className="text-[10.5px] font-extrabold uppercase tracking-wider px-2 py-0.5 rounded-full"
              style={{ background: `${accent}22`, color: accent }}
            >
              {worksheet.type_label}
            </span>
            <span className="text-[11px] font-bold truncate" style={{ color: 'var(--text-light)' }} title={whatsInsideLine(worksheet)}>
              {whatsInsideLine(worksheet, { short: true })}
            </span>
          </div>
          <h3 className="font-serif text-[15.5px] leading-tight line-clamp-2" style={{ color: 'var(--text-dark)' }} title={worksheet.title}>
            {worksheet.title}
          </h3>
          <div className="flex items-center gap-1.5 mt-auto pt-0.5">
            {codes[0] && (
              <span
                className="text-[10.5px] font-extrabold px-1.5 py-0.5 rounded-md"
                style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}
                title="Standard code"
              >
                {codes[0]}
              </span>
            )}
            <span className="text-[10.5px] font-bold truncate" style={{ color: 'var(--text-light)' }}>
              {gradeLabelOf(worksheet)} · {worksheet.subject}
            </span>
          </div>
        </div>
        <div className="px-2.5 pb-2.5 grid grid-cols-2 gap-1.5">
          <button
            type="button"
            onClick={() => onPreview(worksheet)}
            className="flex items-center justify-center gap-1 rounded-lg py-1.5 text-[12px] font-bold"
            style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}
          >
            <Eye className="w-3.5 h-3.5" /> Preview
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onUse(worksheet)}
            className="flex items-center justify-center gap-1 rounded-lg py-1.5 text-[12px] font-extrabold text-white disabled:opacity-60"
            style={{ background: 'var(--coral)' }}
          >
            {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />} Use
          </button>
        </div>
      </article>
    );
  }

  return (
    <article
      className="hover-lift flex flex-col rounded-2xl overflow-hidden"
      style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', boxShadow: '0 4px 16px var(--shadow)' }}
    >
      <div className="h-1.5" style={{ background: accent }} />
      <div className="p-4 flex-1 flex flex-col gap-2">
        <div className="flex items-start justify-between gap-2">
          <span
            className="text-[11px] font-extrabold uppercase tracking-wider px-2 py-0.5 rounded-full"
            style={{ background: `${accent}22`, color: accent }}
          >
            {worksheet.type_label}
          </span>
          <span className="text-[11px] font-bold" style={{ color: 'var(--text-light)' }}>
            {gradeLabelOf(worksheet)} · {worksheet.subject}
          </span>
        </div>

        <h3 className="font-serif text-[18px] leading-tight" style={{ color: 'var(--text-dark)' }}>
          {worksheet.title}
        </h3>

        {worksheet.unit_title && (
          <p className="text-[12.5px] font-semibold" style={{ color: 'var(--text-mid)' }}>{worksheet.unit_title}</p>
        )}

        {worksheet.standard_description && (
          <p className="text-[12.5px] leading-snug line-clamp-2" style={{ color: 'var(--text-mid)' }}>
            {worksheet.standard_description}
          </p>
        )}

        <div className="flex flex-wrap items-center gap-1.5 mt-auto pt-1">
          {codes.map(code => (
            <span
              key={code}
              className="text-[11px] font-extrabold px-2 py-0.5 rounded-md"
              style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}
              title="Standard code"
            >
              {code}
            </span>
          ))}
          <span className="text-[11.5px] font-bold ml-auto" style={{ color: 'var(--text-light)' }}>
            {whatsInsideLine(worksheet)}
          </span>
        </div>
      </div>

      <div className="px-3 pb-3 grid grid-cols-4 gap-1.5">
        <button
          type="button"
          onClick={() => onPreview(worksheet)}
          className="flex items-center justify-center gap-1 rounded-lg py-1.5 text-[12px] font-bold"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}
        >
          <Eye className="w-3.5 h-3.5" /> Preview
        </button>
        <button
          type="button"
          disabled={!pdfFormat}
          onClick={() => {
            if (!pdfFormat) return;
            if (pdfFormat === 'student_pdf' && onPrint) onPrint(worksheet, { download: true });
            else onDownload(worksheet, pdfFormat);
          }}
          className="flex items-center justify-center gap-1 rounded-lg py-1.5 text-[12px] font-bold disabled:opacity-40"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}
          title={pdfFormat === 'student_pdf' ? 'Student PDF' : 'PDF with answer key'}
        >
          <FileDown className="w-3.5 h-3.5" /> PDF
        </button>
        <button
          type="button"
          disabled={!docx}
          onClick={() => docx && onDownload(worksheet, 'docx')}
          className="flex items-center justify-center gap-1 rounded-lg py-1.5 text-[12px] font-bold disabled:opacity-40"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}
          title={docx ? 'Editable Word copy' : 'No Word copy for this sheet'}
        >
          <FileText className="w-3.5 h-3.5" /> DOCX
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => onUse(worksheet)}
          className="flex items-center justify-center gap-1 rounded-lg py-1.5 text-[12px] font-extrabold text-white disabled:opacity-60"
          style={{ background: 'var(--coral)' }}
        >
          {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />} Use
        </button>
      </div>
    </article>
  );
}
