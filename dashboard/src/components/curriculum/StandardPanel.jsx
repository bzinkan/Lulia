'use client';
// One standard, as any tab of Curriculum opens it: what it says, whether it is taught, what is made for it, and Make.
import { Check, Loader2 } from 'lucide-react';
import { gradeLabel } from '@/components/OwnUnitsDialog';
import MakeChoices from './MakeChoices';
import PanelShell, { MadeSheets, shortDate } from './PanelShell';

export default function StandardPanel({ classId, standard, unitName, error, marking, onMark, onClose }) {
  return (
    <PanelShell titleId="standard-title" onClose={onClose}>
      <div className="flex items-center gap-2 mb-3 pr-8">
        <span className="text-[12px] font-mono font-bold px-2 py-0.5 rounded" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>{standard.code}</span>
        {unitName && <span className="text-[12px] truncate" style={{ color: 'var(--text-light)' }}>{unitName}</span>}
        {standard.other_grade && (
          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full flex-shrink-0" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>
            {gradeLabel(standard.grade_level)}
          </span>
        )}
      </div>
      <h3 id="standard-title" className="font-serif text-[19px] leading-snug mb-5" style={{ color: 'var(--text-dark)' }}>
        {standard.loading ? 'Loading…' : standard.description || "Lulia doesn't have the wording for this standard yet."}
      </h3>

      {standard.taught ? (
        <div className="flex items-center gap-2 rounded-xl px-3 py-2.5 mb-5" style={{ background: 'var(--green-bg, #DCFCE7)' }}>
          <Check className="w-4 h-4 flex-shrink-0" style={{ color: 'var(--green-text, #16A34A)' }} />
          <span className="flex-1 text-[13px] font-semibold" style={{ color: 'var(--green-text, #16A34A)' }}>Taught {shortDate(standard.taught_at)}</span>
          <button type="button" disabled={marking === standard.code} onClick={() => onMark(standard.code, false)}
            className="text-[12px] font-semibold underline disabled:opacity-50" style={{ color: 'var(--text-mid)' }}>
            Undo
          </button>
        </div>
      ) : (
        <button type="button" disabled={marking === standard.code} onClick={() => onMark(standard.code, true)}
          className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl font-semibold text-[14px] text-white mb-5 disabled:opacity-50"
          style={{ background: 'var(--sage)' }}>
          {marking === standard.code ? <Loader2 className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
          Mark as taught
        </button>
      )}

      <MadeSheets sheets={standard.sheets} count={standard.sheets_count} label="Made for this standard" />

      {standard.hmh?.length > 0 && (
        <p className="text-[13px] mb-5" style={{ color: 'var(--text-mid)' }}>
          <b style={{ color: 'var(--text-dark)' }}>In HMH:</b>{' '}
          {standard.hmh.slice(0, 6).map((h) => [h.unit, h.label, h.title].filter(Boolean).join(' · ')).join('; ')}
          {standard.hmh.length > 6 && ` and ${standard.hmh.length - 6} more`}
        </p>
      )}
      {error && (
        <p role="alert" className="text-[13px] rounded-lg px-3 py-2 mb-4" style={{ background: 'var(--red-bg, #FEF2F2)', color: 'var(--red, #B91C1C)' }}>{error}</p>
      )}
      <MakeChoices classId={classId} target={{ standard: standard.code }} />
    </PanelShell>
  );
}
