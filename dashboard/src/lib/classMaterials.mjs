// A class's materials as lesson cards (Phase 154), over GET /class-folders/{id}/lessons. Plain functions, so the
// Materials tab and its tests read the same rules: the sections of the page, what each card and each material says,
// which Print button comes first, and what the filters and the search box keep.

import { GROUPS, KINDS } from './materialKinds.mjs';
import { dayWords, sheetStatus } from './printShelf.mjs';

const DAY_MS = 86400000;
const WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function parse(iso) {
  const [y, m, d] = String(iso).split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}
function isoOf(t) {
  return new Date(t).toISOString().slice(0, 10);
}
function between(a, b) {
  return Math.round((parse(b).getTime() - parse(a).getTime()) / DAY_MS);
}
function mondayOf(iso) {
  const d = parse(iso);
  return isoOf(d.getTime() - ((d.getUTCDay() + 6) % 7) * DAY_MS);
}
/** "Dec 3" for 2026-12-03. */
export function shortDay(iso) {
  const d = parse(iso);
  return `${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}`;
}
export function weekday(iso) {
  return WEEKDAYS[parse(iso).getUTCDay()];
}
const lastDay = (card) => (card.days?.length ? card.days[card.days.length - 1] : card.day);
const same = (text) => String(text || '').toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').split(/\s+/).filter(Boolean).join(' ');

/** "Thu Dec 3", or "Mon Nov 30 – Tue Dec 1" for a lesson on days in a row. */
export function dayRange(card) {
  if (!card.days?.length) return '';
  const first = card.days[0];
  const last = lastDay(card);
  return first === last ? dayWords(first) : `${dayWords(first)} – ${dayWords(last)}`;
}

/** "Nov 30 – Dec 4": a school week from its Monday. */
export function weekRange(monday) {
  return `${shortDay(monday)} – ${shortDay(isoOf(parse(monday).getTime() + 4 * DAY_MS))}`;
}

export function isToday(card, today) {
  return (card.days || []).includes(today);
}

/**
 * The page's sections: This week (in day order), Coming up (in day order), Earlier (by week, newest week first, each
 * week in day order) and Not on the calendar (newest made first). A card is in this week when any of its days is.
 * `nextWeekOpen` says the class plans by the calendar and has nothing made for next week yet.
 */
export function sections(cards, today) {
  const start = mondayOf(today);
  const end = isoOf(parse(start).getTime() + 7 * DAY_MS);
  const next = isoOf(parse(end).getTime() + 7 * DAY_MS);
  const week = []; const ahead = []; const past = []; const undated = [];
  for (const card of cards || []) {
    if (!card.days?.length) { undated.push(card); continue; }
    if (card.days.some((d) => d >= start && d < end)) week.push(card);
    else if (card.days[0] >= end) ahead.push(card);
    else past.push(card);
  }
  const byDay = (a, b) => (a.days[0] < b.days[0] ? -1 : a.days[0] > b.days[0] ? 1 : 0);
  week.sort(byDay); ahead.sort(byDay);
  const weeks = new Map();
  for (const card of [...past].sort(byDay)) {
    const monday = mondayOf(card.days[0]);
    if (!weeks.has(monday)) weeks.set(monday, []);
    weeks.get(monday).push(card);
  }
  undated.sort((a, b) => ((a.made || '') < (b.made || '') ? 1 : -1));
  const dated = week.length + ahead.length + past.length > 0;
  return {
    week: { range: weekRange(start), cards: week },
    ahead,
    nextWeek: { monday: end, open: dated && !ahead.some((c) => c.days[0] < next) },
    earlier: [...weeks.entries()].sort((a, b) => (a[0] < b[0] ? 1 : -1))
      .map(([monday, list]) => ({ monday, label: `Week of ${shortDay(monday)}`, cards: list })),
    undated,
  };
}

/** A material's name: its kind, and the day of its lesson when a lesson of several days has two of that kind. */
export function materialName(m, card) {
  const twice = (card.materials || []).filter((x) => x.kind === m.kind).length > 1;
  return m.day_number && twice ? `${m.label} · Day ${m.day_number}` : m.label;
}

/** "Wednesday's lesson" within a week, else "the Nov 24 lesson". */
function lessonOn(reviewsDay, from) {
  return from && between(reviewsDay, from) <= 6 && between(reviewsDay, from) > 0
    ? `${weekday(reviewsDay)}'s lesson` : `the ${shortDay(reviewsDay)} lesson`;
}

/** "You edited it today", "yesterday" or on a day. */
export function editedWords(edited, today) {
  if (!edited) return '';
  if (edited === today) return 'You edited it today';
  if (today && between(edited, today) === 1) return 'You edited it yesterday';
  return `You edited it ${dayWords(edited)}`;
}

const WHAT_IT_IS = {
  teacher_guide: 'For you, to teach from',
  key_terms: 'For students to keep',
  slides: 'To teach from',
  student_slides: 'Students type their answers',
  activity: 'Students do it online',
};

/** What has happened to a material in this class: a sheet's print and papers, slides' copies turned in. */
export function statusWords(m, roster) {
  if (m.printable) return sheetStatus(m, roster);
  if (!m.papers) return '';
  const of = roster ? ` of ${roster}` : '';
  if (m.approved && m.approved === m.papers) return `${m.approved}${of} approved`;
  return `${m.papers}${of} turned in${m.approved ? `, ${m.approved} approved` : ''}`;
}

/** The line under a material's name: what it is for, its own topic when the lesson's name does not say it, what has
 * happened to it in this class, and an edit. */
export function materialNote(m, card, roster, today) {
  const parts = [];
  if (m.kind === 'warm_up') {
    if (m.reviews_day) parts.push(`Reviews ${lessonOn(m.reviews_day, m.day)}`);
    else if (/^earlier skills/i.test(m.reviews || '')) parts.push('Reviews the skills this lesson builds on');
    else if (m.reviews) parts.push(`Reviews ${m.reviews}`);
  } else if (WHAT_IT_IS[m.kind]) {
    parts.push(WHAT_IT_IS[m.kind]);
  }
  const lesson = same(card.title);
  const told = (text) => !!lesson && !!text && (text.includes(lesson) || lesson.includes(text));
  if (m.kind !== 'warm_up' && m.kind !== 'slides' && same(m.title) && !told(same(m.title)) && !told(same(m.topic))) {
    parts.push(m.title);
  }
  const status = statusWords(m, roster);
  if (status) parts.push(status);
  const edit = m.versions > 1 ? editedWords(m.edited, today) : '';
  if (edit) parts.push(edit);
  return parts.join(' · ');
}

/** Whether a material's Print is the card's main button: a sheet for today or a day ahead that has not been printed. */
export function printFirst(m, today) {
  return !!(m.printable && !m.printed_at && !m.papers && m.day && m.day >= today);
}

/** The one material of a card whose Print is the main button: the first, in the lesson's order, that `printFirst`
 * picks. A day's other sheets keep a plain Print, so a card has one button that stands out. */
export function mainPrint(card, today) {
  return (card.materials || []).find((m) => printFirst(m, today))?.assignment_id || null;
}

/** "Print", or "Print for Friday" for a day ahead in this week. */
export function printLabel(m, today) {
  if (!printFirst(m, today) || m.day === today) return 'Print';
  return between(today, m.day) <= 6 ? `Print for ${weekday(m.day)}` : `Print for ${shortDay(m.day)}`;
}

/** What the corner of a card says: papers to approve, sheets to print, or that every paper is approved. */
export function cardStatus(card, today) {
  const materials = card.materials || [];
  const waiting = materials.reduce((n, m) => n + Math.max(0, (m.papers || 0) - (m.approved || 0)), 0);
  if (waiting) return { text: `${waiting} to approve`, tone: 'waiting' };
  const printables = materials.filter((m) => m.printable);
  const unprinted = printables.filter((m) => !m.printed_at && !m.papers);
  const ahead = !!card.days?.length && lastDay(card) >= today;      // a sheet with no day is not owed a print
  if (unprinted.length && ahead) {
    return { text: unprinted.length === printables.length ? 'Not printed yet' : `${unprinted.length} to print`, tone: 'print' };
  }
  if (materials.some((m) => m.papers) && materials.every((m) => !m.papers || m.approved === m.papers)) {
    return { text: 'All approved', tone: 'done' };
  }
  return null;
}

/** The filters a class has: every group with a material in it, and how many. */
export function filtersFor(cards) {
  const counts = {};
  for (const card of cards || []) {
    for (const m of card.materials || []) {
      const group = (KINDS[m.kind] || KINDS.other).group;
      counts[group] = (counts[group] || 0) + 1;
    }
  }
  return GROUPS.filter(([id]) => counts[id]).map(([id, label]) => ({ id, label, count: counts[id] }));
}

function dayText(iso) {
  const d = parse(iso);
  return `${WEEKDAYS[d.getUTCDay()]} ${dayWords(iso)} ${d.getUTCMonth() + 1}/${d.getUTCDate()}`;
}

/**
 * The cards with only the materials a filter and a search keep. A search word may be in the lesson's name or days
 * (then all its materials stay) or in a material's kind, title or status ("not printed", "approve").
 */
export function filterCards(cards, group, query, roster = 0) {
  const words = String(query || '').toLowerCase().split(/\s+/).filter(Boolean);
  const out = [];
  for (const card of cards || []) {
    const cardText = [card.title, ...(card.days || []).map(dayText)].join(' ').toLowerCase();
    const kept = (card.materials || []).filter((m) => {
      if (group && group !== 'all' && (KINDS[m.kind] || KINDS.other).group !== group) return false;
      if (!words.length) return true;
      const text = `${cardText} ${m.label} ${m.title} ${m.reviews || ''} ${statusWords(m, roster)}`.toLowerCase();
      return words.every((w) => text.includes(w));
    });
    if (kept.length) out.push(kept.length === card.materials.length ? card : { ...card, materials: kept });
  }
  return out;
}

/** "4 lessons · 11 materials". */
export function countWords(cards) {
  const lessons = cards.length;
  const materials = cards.reduce((n, c) => n + (c.materials || []).length, 0);
  return `${lessons} ${lessons === 1 ? 'lesson' : 'lessons'} · ${materials} ${materials === 1 ? 'material' : 'materials'}`;
}
