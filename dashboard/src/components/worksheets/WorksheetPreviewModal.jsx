'use client';

import ExportIcon from '@/components/exports/ExportIcon';
import { useEffect } from 'react';
import { createPortal } from 'react-dom';
import { X, ExternalLink, FileDown, Plus, Loader2, KeyRound, Printer } from 'lucide-react';
import { TYPE_COLORS } from '@/lib/worksheetLibrary';
import { whatsInsideLine } from './WorksheetCard';

function hasFormat(worksheet, format) {
  return (worksheet?.formats || []).some(f => f.format === format);
}

/**
 * Preview + act on one worksheet. The HTML renders in an iframe from a short-lived
 * presigned URL; the student variant has no answer key. Printing opens the student
 * PDF (or the HTML) in a new tab because the iframe is cross-origin.
 */
export default function WorksheetPreviewModal({
  worksheet, url, variant, loading, onVariantChange, onClose,
  onDownload, onPrint, onUse, classes, classId, onClassChange, using, message, error,
}) {
  useEffect(() => {
    function onKey(e) { if (e.key === 'Escape') onClose(); }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  if (!worksheet || typeof document === 'undefined') return null;
  const accent = TYPE_COLORS[worksheet.activity_type] || 'var(--teal)';
  const studentPdf = hasFormat(worksheet, 'student_pdf');
  const teacherPdf = hasFormat(worksheet, 'teacher_pdf');
  const docx = hasFormat(worksheet, 'docx');

  const btn = (extra = {}) => ({
    background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)', ...extra,
  });

  // Portal to <body>: the app shell's main area is its own stacking context, so a
  // fixed overlay rendered inside it would still sit under the fixed sidebar.
  return createPortal(
    <div className="fixed inset-0 z-[100] flex items-center justify-center p-3 md:p-6" style={{ background: 'rgba(61,43,31,0.45)' }} onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={worksheet.title}
        onClick={e => e.stopPropagation()}
        className="w-full max-w-5xl h-[92dvh] rounded-2xl overflow-auto flex flex-col"
        style={{ background: 'var(--warm-bg)', border: '1px solid var(--border)', boxShadow: '0 20px 60px var(--shadow-md)' }}
      >
        <header className="px-4 py-3 flex flex-wrap items-start gap-3" style={{ background: 'var(--warm-card)', borderBottom: '1px solid var(--border)' }}>
          <div className="w-1.5 self-stretch rounded-full" style={{ background: accent }} />
          <div className="flex-1 min-w-0 basis-52">
            <p className="text-[11px] font-extrabold uppercase tracking-wider" style={{ color: accent }}>
              {worksheet.type_label} · {worksheet.grade_level === 'K' ? 'Kindergarten' : `Grade ${worksheet.grade_level}`} · {worksheet.subject}
            </p>
            <h2 className="font-serif text-[22px] leading-tight truncate" style={{ color: 'var(--text-dark)' }}>{worksheet.title}</h2>
            <p className="text-[12.5px] font-semibold truncate" style={{ color: 'var(--text-mid)' }}>
              {(worksheet.standards || []).join(' · ')}{worksheet.standard_description ? ` — ${worksheet.standard_description}` : ''}
            </p>
            <p className="text-[12px] font-bold" style={{ color: 'var(--text-light)' }}>{whatsInsideLine(worksheet)} · answer key included</p>
          </div>
          <div className="flex items-center gap-2 ml-auto">
            <div className="flex rounded-full overflow-hidden text-[12px] font-bold" style={{ border: '1px solid var(--border)' }}>
              <button type="button" aria-pressed={variant === 'student'} onClick={() => onVariantChange('student')} className="px-3 py-2" style={{ background: variant === 'student' ? 'var(--action-terracotta)' : 'var(--cream)', color: variant === 'student' ? '#fff' : 'var(--text-mid)' }}>
                Student view
              </button>
              <button type="button" aria-pressed={variant === 'teacher'} onClick={() => onVariantChange('teacher')} className="px-3 py-2 flex items-center gap-1" style={{ background: variant === 'teacher' ? 'var(--warm-brown)' : 'var(--cream)', color: variant === 'teacher' ? '#fff' : 'var(--text-mid)' }}>
                <KeyRound className="w-3 h-3" /> With key
              </button>
            </div>
            <button type="button" onClick={onClose} aria-label="Close" className="p-1.5 rounded-lg" style={btn()}>
              <X className="w-4 h-4" />
            </button>
          </div>
        </header>

        <div className="flex-1 min-h-64 relative" style={{ background: '#fff' }}>
          {loading && (
            <div className="absolute inset-0 flex items-center justify-center gap-2 text-[13px] font-bold" style={{ color: 'var(--text-mid)', background: 'var(--warm-bg)' }}>
              <Loader2 className="w-5 h-5 animate-spin" /> Loading preview…
            </div>
          )}
          {!loading && url && (
            <iframe title={`${worksheet.title} (${variant})`} src={url} className="w-full h-full" sandbox="allow-same-origin allow-popups" />
          )}
          {!loading && !url && error && (
            <div className="absolute inset-0 flex items-center justify-center text-[13px] font-bold px-6 text-center" style={{ color: 'var(--red)' }}>{error}</div>
          )}
        </div>

        <footer className="px-5 py-3 flex flex-wrap items-center gap-2" style={{ background: 'var(--warm-card)', borderTop: '1px solid var(--border)' }}>
          <button type="button" onClick={() => (onPrint ? onPrint(worksheet) : onDownload(worksheet, studentPdf ? 'student_pdf' : 'student_html', { open: true }))} className="flex items-center gap-1 rounded-lg px-3 py-1.5 text-[12.5px] font-bold" style={btn()} title="Opens the student copy in a new tab for printing">
            <Printer className="w-4 h-4" /> Print student copy
          </button>
          <button type="button" disabled={!teacherPdf} onClick={() => onDownload(worksheet, 'teacher_pdf')} className="flex items-center gap-1 rounded-lg px-3 py-1.5 text-[12.5px] font-bold disabled:opacity-40" style={btn()}>
            <FileDown className="w-4 h-4" /> PDF with key
          </button>
          <button type="button" disabled={!studentPdf} onClick={() => (onPrint ? onPrint(worksheet, { download: true }) : onDownload(worksheet, 'student_pdf'))} className="flex items-center gap-1 rounded-lg px-3 py-1.5 text-[12.5px] font-bold disabled:opacity-40" style={btn()}>
            <FileDown className="w-4 h-4" /> Student PDF
          </button>
          <button type="button" disabled={!docx} onClick={() => onDownload(worksheet, 'docx')} className="flex items-center gap-1 rounded-lg px-3 py-1.5 text-[12.5px] font-bold disabled:opacity-40" style={btn()} title={docx ? 'Editable Word copy' : 'No Word copy for this sheet'}>
            <ExportIcon product="docx" size={16} /> DOCX
          </button>
          {url && (
            <a href={url} target="_blank" rel="noreferrer" className="flex items-center gap-1 rounded-lg px-3 py-1.5 text-[12.5px] font-bold" style={btn()}>
              <ExternalLink className="w-4 h-4" /> Open in tab
            </a>
          )}

          <div className="ml-auto flex flex-wrap min-w-0 items-center gap-2">
            {message && <span className="text-[12.5px] font-bold" style={{ color: 'var(--green-text)' }}>{message}</span>}
            <select
              value={classId || ''}
              onChange={e => onClassChange(e.target.value)}
              className="rounded-lg px-2 py-1.5 text-[12.5px] font-semibold max-w-[220px]"
              style={btn()}
              aria-label="Class to add this worksheet to"
            >
              <option value="">No class (my assignments)</option>
              {(classes || []).map(c => (
                <option key={c.class_id} value={c.class_id}>{c.name || c.class_name || `${c.grade_level ?? ''} ${c.subject ?? ''}`.trim()}</option>
              ))}
            </select>
            <button type="button" disabled={using} onClick={() => onUse(worksheet)} className="action-primary flex items-center gap-1 rounded-lg px-4 py-1.5 text-[13px] font-extrabold">
              {using ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />} Use this worksheet
            </button>
          </div>
        </footer>
      </div>
    </div>,
    document.body
  );
}
