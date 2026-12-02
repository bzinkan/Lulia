import { dayLabel } from '@/lib/weekRecap.mjs';

const explanations = {
  unsupported: 'To change the first day or the number of teaching days, use Pack setup.',
  outside: 'That date is outside the school week you’re viewing.',
  closed: 'That date isn’t a teaching day for this week.',
  'too-many': 'That number of teaching days doesn’t fit from the first day to the end of this week.',
  lessons: 'Choose a lesson for each of the proposed days before building the preview.',
  same: 'The preview already has those dates.',
  unavailable: 'Check the planning settings, then try the schedule request again.',
};

export default function ScheduleFeedback({ feedback, applying, disabled, paced, onApply, onCancel }) {
  const { proposal, previousDates, appliedDates, reason, error } = feedback;
  return (
    <div className="mt-3 rounded-xl border px-3 py-2.5 text-[13px]"
      style={{ borderColor: 'var(--border)', background: 'var(--cream)', color: 'var(--text-dark)' }}>
      {proposal || appliedDates ? (
        <>
          <p className="font-bold">{proposal ? 'Apply these dates?' : 'Preview rebuilt'}</p>
          {previousDates.length > 0 && (
            <p><span className="font-bold">{proposal ? 'Current' : 'Previous'}</span> {previousDates.map(dayLabel).join(' · ')}</p>
          )}
          <p><span className="font-bold">{proposal ? 'Proposed' : 'New'}</span> {(proposal?.dates || appliedDates).map(dayLabel).join(' · ')}</p>
        </>
      ) : (
        <p><strong>No dates changed.</strong> {explanations[reason]}</p>
      )}
      {proposal ? (
        <>
          <p className="mt-1" style={{ color: 'var(--text-mid)' }}>
            {applying ? 'Rebuilding your preview…' : 'This rebuilds the preview from its planning settings.'}
          </p>
          {error && <p className="mt-1" style={{ color: 'var(--red, #991b1b)' }}><strong>No dates changed.</strong> {error}</p>}
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <button type="button" onClick={onApply} disabled={disabled}
              className="action-primary rounded-xl px-3 py-2 text-[12px] font-bold">
              Apply schedule
            </button>
            <button type="button" onClick={onCancel} disabled={disabled} className="px-2 py-2 text-[12px] font-bold underline disabled:opacity-50">
              Cancel
            </button>
          </div>
        </>
      ) : reason && (
        <div className="mt-1 flex flex-wrap gap-x-4">
          <a href="#next-week-schedule" className="font-bold underline">Edit schedule</a>
          {paced && <a href="#next-week-lessons" className="font-bold underline">Lessons by day</a>}
          {(reason === 'unsupported' || reason === 'closed') && (
            <a href="/calendar" className="font-bold underline">School days in Calendar</a>
          )}
        </div>
      )}
    </div>
  );
}
