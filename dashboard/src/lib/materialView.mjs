// How a material's page reads (Phase 105).
import { iso, weekNamed } from './schoolWeek.mjs';

// The planner tells the writer that student slides are typed into on a Chromebook by adding this
// to the slides' topic (Phase 85). It is for Lulia, not the teacher, so the page leaves it out.
const SLIDES_INSTRUCTION = /\s*\(a Chromebook slides activity:[^)]*\)\s*$/i;

/** The topic as the teacher should read it. */
export function shownTopic(topic) {
  return String(topic || '').replace(SLIDES_INSTRUCTION, '').trim();
}

/** Student slides are a sheet of questions that Lulia gives as slides; their page opens on the slides. */
export function isStudentSlides(assignment) {
  return assignment?.work_order?.delivery === 'student_slides';
}

/** How Next Week links to a material, so its back link comes back to the same week. */
export function fromNextWeek(week) {
  return `?from=next-week&week=${week}`;
}

/** Where the page's back link goes: to the week on Next Week the teacher came from, else the Calendar. `search` is
 * what the material's next version carries, so it goes back to the same place. */
export function backLink(search) {
  const params = new URLSearchParams(search || '');
  if (params.get('from') !== 'next-week') return { href: '/calendar', label: 'Back to Calendar', search: '' };
  const week = weekNamed(params.get('week'));
  return {
    href: week ? `/next-week?week=${iso(week)}` : '/next-week', label: 'Back to Next Week',
    search: week ? fromNextWeek(iso(week)) : '?from=next-week',
  };
}
