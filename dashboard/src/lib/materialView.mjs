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

/** The same for the Calendar. */
export function fromCalendar(week) {
  return `?from=calendar&week=${week}`;
}

/** How a class folder links to a material. A sheet printed for two classes is in both folders, so the address says which
 * class the teacher opened it in. */
export function fromClassFolder(classId, tab) {
  return `?${new URLSearchParams({ from: 'class', class: classId, tab })}`;
}

const CLASS_ID = /^[0-9a-f-]{36}$/i;

/** Where the page's back link goes: to the week on Next Week or the class folder the teacher came from, else the Calendar.
 * `from` says which of those it was, null when the address does not say; `search` is what the material's next version
 * carries, so it goes back to the same place. */
export function backLink(search) {
  const params = new URLSearchParams(search || '');
  const from = params.get('from');
  const classId = params.get('class') || '';
  if (from === 'class' && CLASS_ID.test(classId)) {
    const tab = /^[a-z]+$/.test(params.get('tab') || '') ? params.get('tab') : 'materials';
    return {
      from, classId, href: `/classes/${classId}?tab=${tab}`, label: 'Back to the class folder', search: fromClassFolder(classId, tab),
    };
  }
  if (from === 'next-week') {
    const week = weekNamed(params.get('week'));
    return {
      from, classId: null, href: week ? `/next-week?week=${iso(week)}` : '/next-week', label: 'Back to Next Week',
      search: week ? fromNextWeek(iso(week)) : '?from=next-week',
    };
  }
  if (from === 'calendar') {
    const week = weekNamed(params.get('week'));
    return {
      from, classId: null, href: week ? `/calendar?week=${iso(week)}` : '/calendar', label: 'Back to Calendar',
      search: week ? fromCalendar(iso(week)) : '?from=calendar',
    };
  }
  return { from: null, classId: null, href: '/calendar', label: 'Back to Calendar', search: '' };
}
