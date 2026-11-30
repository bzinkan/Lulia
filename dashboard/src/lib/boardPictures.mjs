// Stepping through a teacher guide's board pictures (Phase 119). Plain functions, so the page and the tests share them.

/** The page to show after moving `by` pages, kept inside the pages there are. */
export function turned(index, by, count) {
  if (!(count > 0)) return 0;
  return Math.min(Math.max(index + by, 0), count - 1);
}

/** How many pages a key turns: 0 when the key is not for turning. A clicker sends PageUp and PageDown. */
export function turnFor(key) {
  if (['ArrowRight', 'ArrowDown', 'PageDown', ' ', 'Enter'].includes(key)) return 1;
  if (['ArrowLeft', 'ArrowUp', 'PageUp', 'Backspace'].includes(key)) return -1;
  return 0;
}

/** How large a picture can be drawn in a space without being cut off. */
export function fitted(width, height, pictureWidth, pictureHeight) {
  if (!(width > 0 && height > 0 && pictureWidth > 0 && pictureHeight > 0)) return 0;
  return Math.min(width / pictureWidth, height / pictureHeight);
}

/** The finished guide of a day in a week's pack, or null. */
export function guideForDay(materials, day) {
  const key = String(day || '').toLowerCase().slice(0, 3);
  const found = (materials || []).find(m => m.template === 'teacher_guide' && m.status === 'complete' && m.assignment_id
    && String(m.day || '').toLowerCase().slice(0, 3) === key);
  return found ? found.assignment_id : null;
}
