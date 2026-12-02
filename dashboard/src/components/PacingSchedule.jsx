import PacingLessonReference from './PacingLessonReference.jsx';
import LessonStandards from './next-week/LessonStandards.jsx';
import { lessonOnDay } from '../lib/hmhMatch.mjs';
import { dayNumbers } from '../lib/weekRecap.mjs';

const schoolDate = new Intl.DateTimeFormat('en-US', {
  weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC',
});

// `from` is the week's first day to plan (Phase 138): the days before it are counted, so a lesson keeps its day
// number, but not shown.
export default function PacingSchedule({ pacing, slots, from = null, onLessonChange, disabled, findingStandards = false, onEditStandards = null }) {
  const lessonsById = new Map(pacing.lessons.map(lesson => [lesson.id, lesson]));
  const choices = pacing.lessons.map(lesson => (
    <option key={lesson.id} value={lesson.id}>
      {lesson.unit_name ? `${lesson.unit_name} · ` : ''}{lesson.title}{lesson.kind === 'assessment' ? ' (assessment)' : ''}
    </option>
  ));

  const numbers = dayNumbers(slots, lessonsById);
  const shown = from ? slots.filter(slot => slot.date >= from) : slots;

  if (!shown.length) {
    return <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
      {pacing.days?.length ? 'There are no teaching days on the calendar from that day on.' : 'There are no teaching days on the calendar this week.'}
    </p>;
  }

  return (
    <fieldset disabled={disabled} className="space-y-2">
      <legend className="text-[12px] font-bold mb-2" style={{ color: 'var(--text-mid)' }}>Lessons by day</legend>
      {shown.map(slot => {
        const lesson = lessonsById.get(slot.lesson_id);
        // A lesson over several days says which of them this is (Phase 83), counted from the days it was really
        // given (Phase 131).
        const day = numbers[slot.date];
        const dayOf = day && day.total > 1 ? `Day ${day.number} of ${day.total}` : null;
        return (
          <div key={slot.date} className="grid sm:grid-cols-[minmax(74px,auto)_1fr] gap-2 rounded-xl p-2.5"
            style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
            <label htmlFor={`pacing-${slot.date}`} className="self-start pt-1.5 text-[12px] font-bold" style={{ color: 'var(--text-dark)' }}>
              {schoolDate.format(new Date(`${slot.date}T00:00:00Z`))}
            </label>
            <div className="min-w-0">
              <select id={`pacing-${slot.date}`} value={slot.lesson_id ?? ''} onChange={event => onLessonChange(slot.date, event.target.value || null)}
                className="w-full rounded-lg px-2.5 py-1.5 text-[13px]"
                style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}>
                <option value="">No lesson planned</option>
                {choices}
              </select>
              {lesson && (
                <div className="mt-1.5 space-y-1">
                  {dayOf && <p className="text-[12px] font-bold" style={{ color: 'var(--coral)' }}>{dayOf}{day.extra ? ', an extra day' : ''}</p>}
                  <PacingLessonReference lesson={dayOf ? lessonOnDay(lesson, day.number, day.total) : lesson} />
                  {lesson.objective && <p className="text-[12px]" style={{ color: 'var(--text-mid)' }}>{lesson.objective}</p>}
                  <LessonStandards codes={lesson.target_standards} from={lesson.standards_from} known={pacing.standards}
                    finding={findingStandards && lesson.needs_standards} disabled={disabled}
                    onEdit={onEditStandards ? () => onEditStandards(lesson) : null} />
                </div>
              )}
            </div>
          </div>
        );
      })}
    </fieldset>
  );
}
