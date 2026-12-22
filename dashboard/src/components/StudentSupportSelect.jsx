import { STUDENT_SUPPORT } from '@/lib/makeChoices.mjs';

export default function StudentSupportSelect({ value = '', onChange, disabled = false, saved }) {
  const intro = saved && STUDENT_SUPPORT.find(option => option.id === saved);
  return (
    <label className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] font-semibold">
      <span>Before the questions</span>
      <select value={value} onChange={event => onChange(event.target.value)} disabled={disabled}
        className="max-w-full rounded-lg border border-[var(--border)] bg-white px-2 py-1.5 text-sm font-normal">
        {STUDENT_SUPPORT.map(option => <option key={option.id} value={option.id}>
          {!option.id && intro ? `Class · ${intro.label}` : option.label}
        </option>)}
      </select>
    </label>
  );
}
