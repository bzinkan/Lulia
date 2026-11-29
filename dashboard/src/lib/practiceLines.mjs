// Practice lines on Next Week (Phase 82; several days a line since Phase 105).
// The editor keeps one line per practice, with the days it is on: { days: ['tue', 'thu'], site, what, ref }.
// The plan keeps one entry a day ({ day, site, what, ref }), which is what the planner, the day cards,
// the Calendar and Assign in Chrome read, so a line is sent as one entry for each of its days.

const WEEK = ['mon', 'tue', 'wed', 'thu', 'fri'];

/** A new line, on the week's first planned day. */
export function newLine(days, site) {
  return { days: days.length ? [days[0].key] : [], site, what: '', ref: null };
}

/** Tap a day: on if it was off, off if it was on, except the line's last planned day, which stays on. */
export function toggleDay(line, key, plannedKeys) {
  const on = (line.days || []).filter(day => plannedKeys.includes(day));
  if (on.includes(key)) {
    if (on.length === 1) return line;
    return { ...line, days: (line.days || []).filter(day => day !== key) };
  }
  return { ...line, days: WEEK.filter(day => day === key || (line.days || []).includes(day)) };
}

/** One entry a planned day for each line that says what to practice, with no repeats. */
export function practicePayload(lines, plannedKeys) {
  const out = [];
  const seen = new Set();
  for (const line of lines) {
    const what = String(line.what || '').trim();
    if (!what) continue;
    for (const day of WEEK) {
      if (!(line.days || []).includes(day) || !plannedKeys.includes(day)) continue;
      const entry = { day, site: line.site, what, ...(line.ref ? { ref: line.ref } : {}) };
      const key = JSON.stringify([day, line.site, what, line.ref || null]);
      if (!seen.has(key)) { seen.add(key); out.push(entry); }
    }
  }
  return out;
}

/** A stored week's entries as the editor's lines again: one line per practice, with all its days. */
export function linesFromEntries(entries) {
  const lines = [];
  const byKey = new Map();
  for (const entry of entries || []) {
    if (!entry || !WEEK.includes(entry.day)) continue;
    const key = JSON.stringify([entry.site, entry.what, entry.ref || null]);
    let line = byKey.get(key);
    if (!line) {
      line = { days: [], site: entry.site, what: entry.what, ref: entry.ref || null };
      byKey.set(key, line);
      lines.push(line);
    }
    if (!line.days.includes(entry.day)) line.days = WEEK.filter(day => day === entry.day || line.days.includes(day));
  }
  return lines;
}

/** The same practice in any order compares equal: the server keeps entries in day order. */
export function practiceKey(list) {
  return JSON.stringify(list.map(line => [line.day, line.site, line.what, line.ref || null]).map(JSON.stringify).sort());
}
