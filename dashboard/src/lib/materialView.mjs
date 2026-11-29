// How a material's page reads (Phase 105).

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

/** Where the page's back link goes: to Next Week when the teacher came from there, else the Calendar. */
export function backLink(search) {
  const from = new URLSearchParams(search || '').get('from');
  return from === 'next-week' ? { href: '/next-week', label: 'Back to Next Week' } : { href: '/calendar', label: 'Back to Calendar' };
}
