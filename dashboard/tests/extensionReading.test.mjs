import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import * as extension from '../../extension/handoff.mjs';
import { readReportPage } from '../../extension/reportPage.mjs';
import { parseHtml } from '../../extension/tests/miniDom.mjs';
import {
  READING_KIND, READING_VERSION,
  cleanReading, extensionIds, frameFromReading, readingTokens, reportTitle,
} from '../src/components/report-share/extensionReading.mjs';
import { makeReview, mergeFrame, requiresReportConfirmation } from '../src/components/report-share/reportEvidence.mjs';

const fixture = readFileSync(new URL('../../extension/fixtures/ixl-score-grid.html', import.meta.url), 'utf8');

// Report message sent for the selected fixture by the extension worker.
function send(provider, doc, readAt = 1_764_000_000_000) {
  return { kind: extension.READING_KIND, version: extension.READING_VERSION, provider, host: 'www.ixl.com', ...readReportPage(doc), readAt };
}

function reading(overrides = {}) {
  return {
    kind: READING_KIND, version: READING_VERSION, provider: 'quill', title: 'Activity Analysis | Quill', headings: [], fields: [],
    table: { headers: ['Student', 'Score (%)'], rows: [['Avery Brooks', '83%'], ['Jordan Kim', '61%']] }, cut: false, readAt: 5,
    ...overrides,
  };
}

test('the dashboard and the extension agree on the handoff', () => {
  assert.equal(READING_KIND, extension.READING_KIND);
  assert.equal(READING_VERSION, extension.READING_VERSION);
});

test('one click on the saved IXL Score Grid lands every student and skill for review', () => {
  const clean = cleanReading(send('ixl', parseHtml(fixture)));
  assert.ok(clean);
  const frame = frameFromReading(clean);
  assert.equal(frame.context.provider, 'ixl');
  assert.equal(frame.context.kind, 'score-grid');
  assert.equal(frame.context.classLabel, 'Room 12 Math');
  assert.equal(frame.context.period, 'Nov 1, 2026 – Nov 21, 2026');
  assert.deepEqual(frame.context.identityLabels, [
    { label: 'Class', value: 'Room 12 Math' },
    { label: 'Grade', value: 'Fifth grade' },
    { label: 'Date range', value: 'Nov 1, 2026 – Nov 21, 2026' },
  ]);
  // The class average column is a summary, not a student.
  assert.deepEqual(frame.rows.map((row) => row.label), ['Avery Brooks', 'Jordan Kim', 'Maya Ortiz', 'Noah Patel', 'Sofia Reyes', 'Liam Walsh']);
  const liam = frame.rows.at(-1);
  assert.deepEqual(liam.cells.map((cell) => [cell.heading, cell.status, cell.value]), [
    ['A.1 Place values', 'pending', null],
    ['A.2 Compare decimals', 'observed', 55],
    ['B.4 Add and subtract fractions', 'observed', 62],
    ['B.7 Multiply fractions', 'observed', 45],
  ]);
  assert.equal(frame.rows[0].cells[0].type, 'smartscore');
  assert.equal(frame.rows[0].cells[0].maximum, 100);

  // Nothing is reviewed until the teacher confirms the report.
  assert.equal(requiresReportConfirmation(null, frame), true);
  const evidence = mergeFrame(null, frame);
  const review = makeReview(evidence, { target: 80, points: 10, mode: 'goal' });
  // Six students by four skills, less the three skills a student has not tried.
  assert.equal(review.grades.filter((grade) => grade.status === 'observed').length, 21);
  assert.equal(review.grades.find((grade) => grade.label === 'Avery Brooks' && grade.heading === 'A.1 Place values').draft, 10);
  assert.equal(review.grades.find((grade) => grade.label === 'Noah Patel' && grade.heading === 'A.1 Place values').draft, 0);
});

test('clicking again on the same page adds nothing new and asks nothing', () => {
  const first = mergeFrame(null, frameFromReading(cleanReading(send('ixl', parseHtml(fixture), 1))));
  const again = frameFromReading(cleanReading(send('ixl', parseHtml(fixture), 2)), first.context);
  assert.equal(requiresReportConfirmation(first, again), false);
  const merged = mergeFrame(first, again);
  assert.equal(merged.rows.length, 6);
  assert.ok(merged.rows.every((row) => row.cells.every((cell) => cell.status !== 'conflict')));
});

test('a table of students down the side reads the same way', () => {
  const frame = frameFromReading(cleanReading(reading({ fields: [{ label: 'Roster', value: 'Room 12 ELA' }, { label: 'Time period', value: 'This week' }] })));
  assert.equal(frame.context.kind, 'activity-analysis');
  assert.equal(frame.context.classLabel, 'Room 12 ELA');
  assert.equal(frame.context.period, 'This week');
  assert.deepEqual(frame.rows.map((row) => [row.label, row.cells[0].type, row.cells[0].value]), [['Avery Brooks', 'percent', 83], ['Jordan Kim', 'percent', 61]]);
});

test('a page that is not a supported report is refused', () => {
  assert.equal(frameFromReading(cleanReading(reading({ title: 'Usage | Quill', headings: ['Usage'] }))), null);
  assert.equal(reportTitle(cleanReading(reading({ title: 'Quill', headings: ['Quill Activity Analysis'] }))), 'Activity Analysis');
});

test('only labels Lulia reads become context; others are dropped', () => {
  const tokens = readingTokens(cleanReading(reading({ fields: [{ label: 'Grade', value: 'Fifth grade' }, { label: 'Class', value: 'Room 12' }] })));
  const texts = tokens.map((token) => token.text);
  assert.ok(texts.includes('Class: Room 12'));
  assert.ok(texts.includes('Grade: Fifth grade'));
  assert.ok(tokens.every((token) => token.confidence === 99));
});

test('an IXL grid with a blank corner cell still names its skills', () => {
  const frame = frameFromReading(cleanReading(reading({
    provider: 'ixl', title: 'Score grid', table: {
      headers: ['', 'Avery Brooks', 'Jordan Kim', ''],
      rows: [['A.1 Place values', '90', '61', 'x'], ['A.2 Compare decimals', '', '77', 'y']],
    },
  })));
  assert.deepEqual(frame.rows.map((row) => [row.label, row.cells.map((cell) => cell.value)]), [['Avery Brooks', [90, null]], ['Jordan Kim', [61, 77]]]);
});

test('a malformed or oversized reading is refused before Lulia reads it', () => {
  assert.ok(cleanReading(reading()));
  for (const bad of [
    null, 'text', reading({ kind: 'other' }), reading({ version: 2 }), reading({ provider: 'khan' }), reading({ provider: 'constructor' }),
    reading({ table: null }), reading({ table: { headers: ['Student'], rows: [['A']] } }),
    reading({ table: { headers: ['Student', 'Score'], rows: [['Avery Brooks']] } }),
    reading({ table: { headers: ['Student', 'Score'], rows: [['Avery Brooks', 83]] } }),
    reading({ table: { headers: ['Student', 'Score'], rows: [] } }),
    reading({ table: { headers: ['Student', 'Score'], rows: Array.from({ length: 401 }, () => ['Avery Brooks', '1']) } }),
  ]) assert.equal(cleanReading(bad), null);
  const long = cleanReading(reading({ title: 'x'.repeat(5000), fields: [{ label: 'Class', value: 7 }] }));
  assert.equal(long.title.length, 200);
  assert.deepEqual(long.fields, []);
});

test('only well-formed extension IDs are used', () => {
  assert.deepEqual(extensionIds(['amkphjjhladbnifgbibnckafibhohaln', 'AMKPHJJHLADBNIFGBIBNCKAFIBHOHALN', 'short', 7, 'amkphjjhladbnifgbibnckafibhohaln']),
    ['amkphjjhladbnifgbibnckafibhohaln']);
  assert.deepEqual(extensionIds(undefined), []);
});

test('a new tab must identify its own report, and changed grade or section starts a review', () => {
  const base = { fields: [{ label: 'Section', value: 'Blue' }] };
  const prior = mergeFrame(null, frameFromReading(cleanReading(reading(base))));
  const unknown = reading({ ...base, title: 'Usage | Quill' });
  assert.equal(frameFromReading(cleanReading(unknown), prior.context), null);
  const other = reading({ fields: [{ label: 'Section', value: 'Green' }] });
  assert.equal(requiresReportConfirmation(prior, frameFromReading(cleanReading(other))), true);
});

test('accepting a live replacement for a sample restores live review permissions', () => {
  const real = frameFromReading(cleanReading(reading()));
  const sample = mergeFrame(null, { ...real, sample: true });
  assert.equal(sample.sample, true);
  assert.equal(requiresReportConfirmation(sample, real), true);
  assert.equal(mergeFrame(null, real).sample, false);
});

test('structured score cells keep normal IXL punctuation, and repeated identical tables preserve duplicate rows', () => {
  const raw = reading({ title: 'Score Grid', provider: 'ixl', table: {
    headers: ['Skill', 'Avery Brooks', 'Jordan Kim', 'Avery Brooks'],
    rows: [['E.4 Estimate quotients: 2-digit divisors', '42', '80', '88']],
  } });
  const first = frameFromReading(cleanReading(raw));
  assert.deepEqual(first.rows.map(row => row.cells[0].value), [42, 80, 88]);
  const review = mergeFrame(null, first);
  const again = frameFromReading(cleanReading({ ...raw, readAt: 10 }));
  assert.equal(requiresReportConfirmation(review, again), false);
  assert.deepEqual(mergeFrame(review, again).rows, review.rows);
});
