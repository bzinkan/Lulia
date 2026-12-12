import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mapScoreTable, reviewCsv, validScoreTable, takeScoreTable } from '../src/lib/scoreTableImport.mjs';

const raw = {
  title: 'Quiz, "A"', partial: true, mode: 'points', maximum: '',
  rows: [['Avery Stone', '17 / 20'], ['Maya Flint', '0/20'], ['Renée O’Neill', 'Excused'],
    ['Jordan Reed', ''], ['Noah Low', 'Absent'], ['Alex "AJ" Finch', '12']],
};

test('score table mapping keeps the chosen scale and distinguishes zero, blank and status', () => {
  const result = mapScoreTable(raw);
  assert.equal(result.error, undefined);
  assert.deepEqual(result.report.rows, [
    ['Avery Stone', '17/20'], ['Maya Flint', '0/20'], ['Renée O’Neill', 'Excused'],
    ['Jordan Reed', ''], ['Noah Low', 'Unrecognized'], ['Alex "AJ" Finch', '12/20'],
  ]);
  assert.equal(result.report.partial, true);
  assert.equal(validScoreTable(result.report), true);
  assert.match(reviewCsv(result.report), /"Alex ""AJ"" Finch","12\/20"/);
  assert.match(reviewCsv(result.report), /^"Student Name","Score"/);
});

test('requires an explicit scale and rejects conflicting point maxima', () => {
  const base = { ...raw, rows: [['Maya Flint', '0'], ['Jordan Reed', '85']] };
  assert.ok(mapScoreTable({ ...base, mode: '' }).error);
  assert.ok(mapScoreTable(base).error);
  assert.ok(mapScoreTable({ ...raw, maximum: '10' }).error);
  assert.ok(mapScoreTable({ ...raw, mode: 'percent' }).error);
  assert.equal(mapScoreTable({ ...base, mode: 'percent' }).report.rows[0][1], '0%');
  assert.equal(validScoreTable({ title: 'Quiz', rows: [['Avery Stone', '80']] }), false);
});

test('supports score text spellings already accepted by the gradebook parser', () => {
  const result = mapScoreTable({ ...raw, rows: [['Maya Flint', '+8'], ['Jordan Reed', '8 of 10'],
    ['Avery Stone', '8/10 points']] });
  assert.deepEqual(result.report?.rows.map(([, value]) => value), ['8/10', '8/10', '8/10']);
});

test('handoff is bound to the authenticated review tab and can be claimed once', () => {
  const id = 'b9142d3d-78a6-43c1-a635-8189553d8dba';
  const review = { origin: 'https://lulialessonlab.com', url: 'https://lulialessonlab.com/grades/score-table#' + id,
    tab: { id: 42 }, frameId: 0 };
  const report = mapScoreTable(raw).report;
  const transfers = new Map([[id, { tabId: 42, expires: 4000, report }]]);
  for (const wrong of [{ tab: { id: 41 } }, { frameId: 1 }, { origin: 'https://school.example' },
    { url: review.origin + '/grades' }]) {
    assert.equal(takeScoreTable(transfers, id, { ...review, ...wrong }, 100), null);
  }
  assert.equal(takeScoreTable(transfers, id, review, 100), report);
  assert.equal(takeScoreTable(transfers, id, review, 101), null);
  transfers.set(id, { tabId: 42, expires: 4000, report });
  assert.equal(takeScoreTable(transfers, id, review, 4000), null);
});
