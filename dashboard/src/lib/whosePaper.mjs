// Whose a scanned paper is (Phases 181 and 187). A paper printed without codes may be any of the teacher's
// students, because one stack can hold two classes; once named it files in its student's class. A coded paper's
// class is its code's (decision 39), so its list is that class alone. Nothing here reads a name off a page:
// the teacher says whose each paper is, or checks the name Lulia read on it against its picture (Phase 189).

export function studentLabel(st) {
  return st.display_name ? `${st.display_name} (#${st.class_number})` : `Student ${st.class_number}`;
}

/**
 * The lists "Whose paper is this?" offers, as `[{ class_id, name, students }]`: the paper's own class first, then,
 * for a paper with no code, the teacher's other classes in their order. A student who already has a paper of the
 * same sheet in the stack (`taken`) is left out, and so is a class with nobody left to choose.
 */
export function whoseGroups({ classes = [], rosters = {}, ownClassId = null, ownClassName = null, plain = false, taken = [] } = {}) {
  const skip = new Set(taken);
  const nameOf = new Map(classes.map((c) => [c.class_id, c.name]));
  const order = ownClassId ? [ownClassId] : [];
  if (plain) {
    for (const c of classes) if (c.class_id && !order.includes(c.class_id)) order.push(c.class_id);
  }
  return order
    .map((id) => ({
      class_id: id,
      name: nameOf.get(id) || (id === ownClassId ? ownClassName : null) || 'A class',
      students: (rosters[id] || []).filter((st) => !skip.has(st.student_id)),
    }))
    .filter((g) => g.students.length);
}

/** A student's name as the paper's header shows it, without their class number. */
export function bareName(label) {
  return String(label || '').replace(/\s*\(#-?\d+\)\s*$/, '').trim() || 'this student';
}

/** "Papers read": while a paper has no name it may be any class's, so there is nothing yet to count it against. */
export function papersRead(copies, rosterSize, unnamed) {
  const read = copies.length;
  return unnamed || !rosterSize ? String(read) : `${read} of ${Math.max(rosterSize, read)}`;
}

/**
 * A paper whose student is the name Lulia read on it (Phase 189), while the teacher can still change it: the page
 * shows the picture of the name beside the student, and the list to choose another.
 */
export function nameToCheck(paper) {
  return !!(paper && paper.plain && paper.read_name && paper.student_id && !paper.approved_at && paper.review_state !== 'approved');
}

/** What the page says under a paper whose name was read. */
export const READ_NAME_LINE = 'Lulia read this name on the paper. Check it against the picture.';

/** A paper's note without the sentence that only says its name was read: the line above says that. */
export function noteBesideName(paper) {
  const note = String(paper?.note || '');
  return (nameToCheck(paper) ? note.replace('Lulia read the name on this paper.', '') : note).trim() || null;
}

/** The blocker the server gives a paper with no student (`grade_review.blockers`). */
export const SAY_WHOSE = 'Say whose paper this is.';

/**
 * A paper graded from Google Classroom whose student is not on the class list (2026-12-09): Classroom gave the name,
 * so the page offers to put it on the list. The name, or null for any other paper.
 */
export function classroomName(paper) {
  if (!paper || paper.student_id || !paper.class_id || !paper.classroom) return null;
  if (paper.approved_at || paper.review_state === 'approved') return null;
  return String(paper.student_name || '').replace(/\s+/g, ' ').trim() || null;
}

/** What the page says over the button, in place of "Say whose paper this is." */
export function notOnListLine(name, className) {
  const list = className ? `${className}’s class list` : 'this class’s list';
  return `${name} is in your Google Classroom course but not on ${list} in Lulia.`;
}

/** What the page says once the name is on the list and the paper is theirs. */
export function addedLine(result, className) {
  const who = bareName(result?.student_name);
  const where = className || 'the class';
  return result?.added === false
    ? `${who} was already on ${where}’s list, so the paper is theirs now.`
    : `Added ${who} to ${where}’s list, and the paper is theirs.`;
}

/** The classes whose lists must be read to name these papers: every class of the teacher's when a paper has no code. */
export function rostersToLoad(papers = [], classes = []) {
  const ids = new Set();
  for (const p of papers) {
    if ((p.student_id && !nameToCheck(p)) || !p.class_id) continue;
    ids.add(p.class_id);
    if (p.plain) for (const c of classes) if (c.class_id) ids.add(c.class_id);
  }
  return [...ids].sort();
}

/** The students of the stack who already have a paper of this sheet, so the same name is not offered twice. */
export function takenFor(paper, papers = []) {
  return papers
    .filter((p) => p.submission_id !== paper.submission_id && p.student_id && p.assignment_id === paper.assignment_id)
    .map((p) => p.student_id);
}

/** What the stack's line about one class says while its papers with no code have no names. */
export function unnamedLine(unnamed, classCount) {
  if (!unnamed) return '';
  const which = classCount > 1 ? ' A paper can be any of your classes’, and it goes to that student’s class.' : '';
  return `. ${unnamed === 1 ? '1 paper has' : `${unnamed} papers have`} no code, so say whose ${unnamed === 1 ? 'it is' : 'each is'} below.${which} Then Lulia can say who is not in the stack.`;
}

/** The line about papers the teacher left out of a stack. */
export function leftOutLine(count) {
  if (!count) return null;
  return count === 1
    ? '1 paper was left out: you said it is none of your students’. Its pages stay in the stack, unread.'
    : `${count} papers were left out: you said they are none of your students’. Their pages stay in the stack, unread.`;
}
