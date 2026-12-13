'use client';
// Which week Next Week is showing, in words, and the way to another one. The page opens on the week under way until
// Friday afternoon, so its name alone does not say which week is on screen: the header does ("This week · Dec 7 – 11"),
// with an arrow to the week on either side and a tap to this week or next week. From Thursday, or once this week is
// built, the page also leads on to next week (NextWeekLead), which until now was a date box in Pack setup.
import { useEffect, useState } from 'react';
import { ArrowRight, ChevronLeft, ChevronRight } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { addDays, iso, leadState, weekJumps, weekRange, weekTitle, weekToLeadTo } from '@/lib/schoolWeek.mjs';
import styles from './WeekNav.module.css';

/** The week on screen with a step to the week before and after, and a tap to this week and next week. */
export default function WeekNav({ weekStart, disabled, onOpen }) {
  return (
    <div className={styles.nav} role="group" aria-label="Week">
      <button type="button" className={styles.step} disabled={disabled} onClick={() => onOpen(addDays(weekStart, -7))}
        aria-label="The week before" title="The week before">
        <ChevronLeft size={17} aria-hidden="true" />
      </button>
      <strong className={styles.title} aria-live="polite">{weekTitle(weekStart)}</strong>
      <button type="button" className={styles.step} disabled={disabled} onClick={() => onOpen(addDays(weekStart, 7))}
        aria-label="The week after" title="The week after">
        <ChevronRight size={17} aria-hidden="true" />
      </button>
      {weekJumps(weekStart).map(jump => (
        <button key={jump.label} type="button" className={styles.jump} disabled={disabled} onClick={() => onOpen(jump.monday)}>
          {jump.label}
        </button>
      ))}
    </div>
  );
}

const SAYS = {
  open: 'Nothing is built for it yet.',
  planned: 'Its lessons are on your plan, and nothing is made for them yet.',
  unknown: '',                // its days could not be read: say only which week it is
};

/**
 * Over the week under way, from Thursday or once that week is built: next week, one tap away. It reads the days the
 * Calendar reads, so it says nothing of a week with no school or one whose lessons are already built.
 */
export function NextWeekLead({ classId, weekStart, built, disabled, onOpen }) {
  const target = weekToLeadTo(weekStart, { built });
  const targetDay = target ? iso(target) : '';
  const [read, setRead] = useState(null);       // { week, days }; days is null when they could not be read

  useEffect(() => {
    if (!classId || !targetDay) return undefined;
    let current = true;
    const [y, m, d] = targetDay.split('-').map(Number);
    const friday = iso(addDays(new Date(y, m - 1, d), 4));
    apiFetch(`/api/v1/teacher-calendar/days?start=${targetDay}&end=${friday}&class_id=${classId}`)
      .then(data => { if (current) setRead({ week: targetDay, days: data.days || [] }); })
      .catch(() => { if (current) setRead({ week: targetDay, days: null }); });
    return () => { current = false; };
  }, [classId, targetDay]);

  if (!target || read?.week !== targetDay) return null;
  const state = leadState(read.days);
  if (!state) return null;
  return (
    <section className={styles.lead} aria-label="Next week">
      <p>
        <strong>Next week is {weekRange(target)}.</strong>{SAYS[state] && ` ${SAYS[state]}`}
      </p>
      <button type="button" className="action-primary" disabled={disabled} onClick={() => onOpen(target)}>
        {state === 'planned' ? 'Make next week' : 'Plan next week'} <ArrowRight size={16} aria-hidden="true" />
      </button>
    </section>
  );
}
