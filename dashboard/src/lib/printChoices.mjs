// What the Print window says, and who a print is for (Phase 151). No React, so the
// words can be tested alone.

/** "Ava Moss", "Ava Moss and Ben Ortiz", "Ava Moss, Ben Ortiz and 2 more". */
export function namesLine(names, limit = 3) {
  const list = (names || []).filter(Boolean);
  if (list.length <= 1) return list[0] || '';
  if (list.length <= limit) return `${list.slice(0, -1).join(', ')} and ${list[list.length - 1]}`;
  return `${list.slice(0, limit - 1).join(', ')} and ${list.length - (limit - 1)} more`;
}

/** A student's name on the list: their name, else "Student 7". */
export function studentName(student) {
  const name = (student?.display_name || '').trim();
  if (name) return name;
  return student?.class_number != null ? `Student ${student.class_number}` : 'Student';
}

/** The line under "Ready for …" once the PDF is made. `names` are the students chosen. */
export function resultLine(result, names = []) {
  if (!result.coded) return result.reason;
  if (result.kind === 'master') return 'One master to photocopy. Students fill in their class number.';
  if (result.kind === 'students') {
    const n = result.copies || names.length;
    return `${n === 1 ? 'A copy' : `${n} copies`} for ${namesLine(names) || 'the students you chose'}, with ${n === 1 ? 'their' : 'each one’s'} own code.`;
  }
  const students = result.copies - (result.spares || 0);
  const spare = result.spares ? `, plus ${result.spares} spare${result.spares === 1 ? '' : 's'}` : '';
  return `${students} cop${students === 1 ? 'y' : 'ies'}, one for each student${spare}.`;
}

/** The chosen students' ids in the class list's order, leaving out any no longer on it. */
export function chosenIds(roster, chosen) {
  const wanted = new Set(chosen || []);
  return (roster || []).filter((s) => wanted.has(s.student_id)).map((s) => s.student_id);
}

/** What a button calls a student: "Dee" for Dee Park, all of "Student 4" for a number. */
export function firstName(name) {
  const text = String(name || '').trim();
  if (!text) return 'them';
  if (/^Student \d+$/.test(text) || /^Former student$/.test(text)) return text;
  return text.split(/\s+/)[0];
}
