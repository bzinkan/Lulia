// How a material's page reads (Phase 105).
import { iso, weekNamed } from './schoolWeek.mjs';

// The planner tells the writer that student slides are typed into on a Chromebook by adding this
// to the slides' topic (Phase 85). It is for Lulia, not the teacher, so the page leaves it out.
const SLIDES_INSTRUCTION = /\s*\(a Chromebook slides activity:[^)]*\)\s*$/i;
// The same for the questions Lulia writes for a class game (Phase 152; `class_games.WRITER_NOTE`).
const GAME_INSTRUCTION = /\s*\(a quick class game:[^)]*\)\s*$/i;

/** The topic as the teacher should read it. */
export function shownTopic(topic) {
  return String(topic || '').replace(SLIDES_INSTRUCTION, '').replace(GAME_INSTRUCTION, '').trim();
}

/** Student slides are a sheet of questions that Lulia gives as slides; their page opens on the slides. */
export function isStudentSlides(assignment) {
  return assignment?.work_order?.delivery === 'student_slides';
}

/** What a material on Create is called, and whether it is shown as slides. `artifact` is the thread's summary of it. */
export function isSlides(artifact) {
  return artifact?.output_template_id === 'slide_deck' || artifact?.delivery === 'student_slides';
}

/** The steps shown while a material is made. Slides have no brief and no answer key of their own to check. */
export const SHEET_STAGES = [
  { id: 'brief', label: 'Reading the standards' },
  { id: 'writing', label: 'Writing the questions' },
  { id: 'checking', label: 'Checking the answer key' },
  { id: 'rendering', label: 'Laying out the sheet' },
];
/** Science pictures painted by Sunburst (Phase 173): a step only while a material that asked for them is at it. */
const DRAWING = { id: 'drawing', label: 'Drawing the pictures' };

export function stagesFor(artifact) {
  const stages = baseStages(artifact);
  if (artifact?.stage !== 'drawing' || stages.some((s) => s.id === 'drawing')) return stages;
  const at = stages.findIndex((s) => s.id === 'rendering');
  return [...stages.slice(0, at), DRAWING, ...stages.slice(at)];
}

function baseStages(artifact) {
  if (artifact?.output_template_id === 'teacher_guide') {
    return [
      { id: 'writing', label: 'Writing the guide' },
      { id: 'checking', label: 'Checking every answer' },
      { id: 'rendering', label: 'Drawing the pictures' },
    ];
  }
  if (artifact?.output_template_id === 'key_terms') {       // Phase 184: the server's KEY_TERMS_STAGE_LABELS
    return [
      { id: 'writing', label: 'Choosing the words' },
      { id: 'checking', label: 'Checking the definitions' },
      { id: 'rendering', label: 'Laying out the list' },
    ];
  }
  if (artifact?.output_template_id === 'slide_deck') {
    return [
      { id: 'writing', label: 'Writing the slides' },
      { id: 'checking', label: 'Checking every slide' },
      { id: 'rendering', label: 'Laying out the slides' },
    ];
  }
  if (artifact?.delivery === 'student_slides') {
    return SHEET_STAGES.map((stage) => (stage.id === 'rendering' ? { ...stage, label: 'Laying out the slides' } : stage));
  }
  return SHEET_STAGES;
}

/** How Next Week links to a material, so its back link comes back to the same week. */
export function fromNextWeek(week) {
  return `?from=next-week&week=${week}`;
}

/** The same for the Calendar. */
export function fromCalendar(week) {
  return `?from=calendar&week=${week}`;
}

/** The same for the Today page (Phase 167). */
export function fromToday() {
  return '?from=today';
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
      from, classId: null, href: week ? `/next-week?week=${iso(week)}` : '/next-week', label: 'Back to Week Plan',
      search: week ? fromNextWeek(iso(week)) : '?from=next-week',
    };
  }
  if (from === 'library') {
    const viewedClass = CLASS_ID.test(classId) ? classId : null;
    const unit = params.get('unit');
    const inFolder = viewedClass && (unit === 'unassigned' || CLASS_ID.test(unit || ''));
    const search = new URLSearchParams({ from, ...(viewedClass && { class: viewedClass }), ...(inFolder && { unit }) });
    const href = inFolder ? `/library?unit=${unit}` : '/library';
    return { from, classId: viewedClass, href, label: 'Back to the Library', search: `?${search}` };
  }
  if (from === 'today') {
    return { from, classId: null, href: '/dashboard', label: 'Back to Today', search: fromToday() };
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
