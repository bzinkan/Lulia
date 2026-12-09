'use client';

import { useEffect, useState } from 'react';
import { Loader2, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useCloseGuard } from '@/components/CloseGuard';
import { changedFrom } from '@/lib/closeGuard.mjs';
import { StandardPicker, gradeLabel } from '@/components/OwnUnitsDialog';
import { emptyStandards, standardsSource } from '@/lib/lessonStandards.mjs';

/** A lesson's standards, where they came from, and a way to change them (Phase 109). */
export default function LessonStandards({ codes, from, known, finding = false, wordings = false, disabled = false, onEdit = null }) {
  const list = codes || [];
  return (
    <div className="text-[12px]" style={{ color: 'var(--text-mid)' }} aria-live="polite">
      {list.length > 0 ? (
        <div className={wordings ? 'space-y-1' : 'flex flex-wrap items-center gap-1.5'}>
          {list.map(code => {
            const standard = known?.[code];
            const chip = (
              <span className="font-mono font-bold text-[11px] px-1.5 py-0.5 rounded whitespace-nowrap" title={standard?.description || undefined}
                style={{ background: 'white', color: 'var(--text-dark)', border: '1px solid var(--border)' }}>
                {code}
              </span>
            );
            const borrowed = standard?.other_grade && (
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>
                {gradeLabel(standard.grade)}
              </span>
            );
            return wordings ? (
              <div key={code} className="flex items-start gap-2">
                {chip}{borrowed}<span className="flex-1 min-w-0">{standard?.description || ''}</span>
              </div>
            ) : <span key={code} className="inline-flex items-center gap-1">{chip}{borrowed}</span>;
          })}
          <span className="inline-flex items-center gap-2">
            <span style={{ color: 'var(--text-light)' }}>{standardsSource(from)}</span>
            {onEdit && <EditButton onEdit={onEdit} disabled={disabled} label="Change" />}
          </span>
        </div>
      ) : (
        <p className="inline-flex flex-wrap items-center gap-2">
          {finding && <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden />}
          <span>{emptyStandards(from, finding)}</span>
          {onEdit && !finding && <EditButton onEdit={onEdit} disabled={disabled} label="Add standards" />}
        </p>
      )}
    </div>
  );
}

function EditButton({ onEdit, disabled, label }) {
  return (
    <button type="button" onClick={onEdit} disabled={disabled}
      className="font-bold underline underline-offset-2 disabled:opacity-50" style={{ color: 'var(--coral)' }}>
      {label}
    </button>
  );
}

function plainError(error) {
  const match = String(error?.message || '').match(/^API \d+: ([\s\S]*)$/);
  try {
    const body = JSON.parse(match?.[1] || '');
    const said = body.error || body.detail;
    if (typeof said === 'string') return said;
  } catch { /* not a sentence from Lulia */ }
  return "Lulia couldn't save that. Check your connection and try again.";
}

/** Choose a lesson's standards: the state's own for this grade and the grades beside it. */
export function StandardsDialog({ classId, title, codes: start, known, canReset = false, onSave, onClose }) {
  const [catalog, setCatalog] = useState(null);
  const [codes, setCodes] = useState(start);
  const [offered, setOffered] = useState(start);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let open = true;
    apiFetch(`/api/v1/classes/${classId}/intelligence/curriculum/catalog`)
      .then(data => { if (open) setCatalog(data); })
      .catch(() => { if (open) setError("Lulia couldn't load the standards. Close this and try again."); });
    return () => { open = false; };
  }, [classId]);

  async function save(value) {
    setBusy(true); setError('');
    try {
      await onSave(value);
      onClose();
    } catch (e) {
      setError(plainError(e));
      setBusy(false);
    }
  }

  const wording = Object.fromEntries(Object.entries(known || {}).map(([code, s]) => [code, { ...s, grade_level: s.grade }]));
  const unsaved = changedFrom([...(start || [])].sort(), [...codes].sort());
  const { requestClose, guard } = useCloseGuard(unsaved, onClose, { what: 'your choice of standards' });

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-[60]" onClick={busy ? undefined : requestClose}>
      <div role="dialog" aria-modal="true" aria-labelledby="lesson-standards-title"
        className="rounded-card p-6 w-full max-w-xl mx-4 max-h-[88vh] overflow-y-auto"
        style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
        onClick={e => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 id="lesson-standards-title" className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>Standards for this lesson</h3>
            <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{title}</p>
          </div>
          <button type="button" aria-label="Close" onClick={requestClose} disabled={busy} className="p-1 rounded-lg" style={{ color: 'var(--text-mid)' }}>
            <X className="w-5 h-5" />
          </button>
        </div>
        <div className="mt-4">
          <StandardPicker codes={codes} offered={offered} catalog={catalog} known={wording} disabled={busy}
            onChange={(next, list) => { setCodes(next); setOffered(list); }} />
        </div>
        {catalog?.note && <p className="text-[12px] mt-2" style={{ color: 'var(--text-mid)' }}>{catalog.note}</p>}
        {error && <p role="alert" className="text-[13px] mt-3" style={{ color: 'var(--red, #B91C1C)' }}>{error}</p>}
        <p className="text-[12px] mt-3" style={{ color: 'var(--text-light)' }}>
          Every day and sheet of this lesson uses these, this week and when it comes up again.
        </p>
        <div className="flex flex-wrap items-center gap-3 mt-3">
          <button type="button" onClick={() => save(codes)} disabled={busy}
            className="action-primary inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-bold disabled:opacity-50">
            {busy && <Loader2 className="w-4 h-4 animate-spin" aria-hidden />} Save
          </button>
          {canReset && (
            <button type="button" onClick={() => save(null)} disabled={busy}
              className="text-[13px] font-bold underline underline-offset-2 disabled:opacity-50" style={{ color: 'var(--text-mid)' }}>
              Let Lulia find them
            </button>
          )}
        </div>
        {guard}
      </div>
    </div>
  );
}
