import test from 'node:test';
import assert from 'node:assert/strict';
import { cardTitle, focusDay, isOff, nextToPrint, starterQuestions, stripDay, weekIsEmpty } from '../src/lib/todayPage.mjs';
import { menuMark } from '../src/lib/menuMarks.mjs';
import { backLink, fromToday } from '../src/lib/materialView.mjs';

const day = (date, more = {}) => ({ date, weekday: 'mon', school: null, lesson: null, planned: null, materials: [], items: [], ...more });
const sheet = (id, more = {}) => ({ assignment_id: id, title: id, output_template_id: 'worksheet', delivery: null, job: null, printable: true, printed_at: null, ...more });
const WEEK = ['2026-12-07', '2026-12-08', '2026-12-09', '2026-12-10', '2026-12-11'];

test('assistant starts with planning and refers to stacks only for active stack alerts', () => {
  assert.match(starterQuestions()[0], /plan a lesson/);
  assert.doesNotMatch(starterQuestions([]).join(' '), /last stack|needs a sheet/);
  assert.doesNotMatch(starterQuestions([{ kind: 'no_list' }])[0], /stack/);
  for (const kind of ['stack', 'missing']) assert.match(starterQuestions([{ kind }])[0], /stack/);
  assert.match(starterQuestions([{ kind: 'tomorrow' }])[1], /needs a sheet/);
});

test('the card is about today when today is in the week on screen', () => {
  const days = WEEK.map((d) => day(d));
  assert.deepEqual(focusDay(days, '2026-12-09'), { day: days[2], isToday: true });
  assert.equal(cardTitle(true, 'Wednesday'), 'Today’s lesson');
});

test('on a weekend the card is about the coming week’s first school day', () => {
  const days = WEEK.map((d) => day(d));
  days[0].school = { day_type: 'holiday', label: 'No school', is_school_day: false };
  const { day: shown, isToday } = focusDay(days, '2026-12-05');
  assert.equal(shown.date, '2026-12-08');
  assert.equal(isToday, false);
  assert.equal(cardTitle(false, 'Tuesday'), 'Tuesday’s lesson');
  assert.deepEqual(focusDay(null, '2026-12-05'), { day: null, isToday: false });
});

test('a half day is a school day, and a holiday is not', () => {
  assert.equal(isOff(day('2026-12-07', { school: { day_type: 'half_day', is_school_day: true } })), false);
  assert.equal(isOff(day('2026-12-07', { school: { day_type: 'holiday', is_school_day: false } })), true);
  assert.equal(isOff(day('2026-12-07')), false);
});

test('a week is empty only when no day has a lesson, a planned lesson or a sheet', () => {
  assert.equal(weekIsEmpty(WEEK.map((d) => day(d))), true);
  assert.equal(weekIsEmpty([day(WEEK[0]), day(WEEK[1], { planned: { title: 'Cells', of: 1 } })]), false);
  assert.equal(weekIsEmpty([day(WEEK[0], { materials: [sheet('a')] })]), false);
  assert.equal(weekIsEmpty([day(WEEK[0], { lesson: { title: 'Cells' } })]), false);
});

test('the coloured Print is the first sheet of the lesson a student hands in that is not printed', () => {
  const exit = sheet('exit', { output_template_id: 'exit_ticket' });
  const work = sheet('work');
  const warm = sheet('warm', { output_template_id: 'exit_ticket', job: 'warm_up', printed_at: '2026-12-07' });
  const deck = sheet('deck', { output_template_id: 'slide_deck', printable: false });
  assert.equal(nextToPrint([exit, deck, work, warm]).assignment_id, 'work');
  assert.equal(nextToPrint([deck, { ...work, printed_at: '2026-12-07' }]), null);
  assert.equal(nextToPrint([]), null);
});

test('a day of the week strip names its lesson and what is still to print from today on', () => {
  const lesson = { title: 'Food chains' };
  const made = [sheet('a'), sheet('b', { printed_at: '2026-12-08' })];
  assert.deepEqual(stripDay(day('2026-12-09', { lesson, materials: made }), '2026-12-09'), { title: 'Food chains', note: '1 to print', off: false });
  // An earlier day says nothing about printing.
  assert.deepEqual(stripDay(day('2026-12-08', { lesson, materials: made }), '2026-12-09'), { title: 'Food chains', note: '', off: false });
  assert.deepEqual(stripDay(day('2026-12-10', { planned: { title: 'Food webs' } }), '2026-12-09'), { title: 'Food webs', note: 'Planned, not made yet', off: false });
  assert.deepEqual(stripDay(day('2026-12-10', { materials: made }), '2026-12-09'), { title: '', note: '1 to print', off: false });
  assert.deepEqual(stripDay(day('2026-12-08', { materials: made }), '2026-12-09'), { title: '', note: '2 made', off: false });
  assert.deepEqual(stripDay(day('2026-12-11', { school: { day_type: 'pd_day', label: 'Staff day', is_school_day: false } }), '2026-12-09'),
    { title: 'No school', note: 'Staff day', off: true });
});

test('the menu marks papers to review and a week still in preview, and nothing else', () => {
  assert.deepEqual(menuMark('/grades', { papers: 6, draft_week: false }), { text: '6', label: '6 papers to review' });
  assert.deepEqual(menuMark('/grades', { papers: 1 }), { text: '1', label: '1 paper to review' });
  assert.equal(menuMark('/grades', { papers: 140 }).text, '99+');
  assert.equal(menuMark('/grades', { papers: 0, draft_week: true }), null);
  assert.equal(menuMark('/next-week', { papers: 3, draft_week: true }).text, 'Draft');
  assert.equal(menuMark('/next-week', { papers: 3, draft_week: false }), null);
  assert.equal(menuMark('/calendar', { papers: 3, draft_week: true }), null);
  assert.equal(menuMark('/grades', null), null);
});

test('a sheet opened from Today goes back to Today, and so does its next version', () => {
  const back = backLink(fromToday());
  assert.equal(back.href, '/dashboard');
  assert.equal(back.label, 'Back to Today');
  assert.equal(back.search, '?from=today');
});
