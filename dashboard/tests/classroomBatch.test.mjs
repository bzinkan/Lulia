import test from 'node:test';
import assert from 'node:assert/strict';
import { batchRows, batchSummary, dayOf, firstTicks, sendEach, sendable, stopsTheRest } from '../src/lib/classroomBatch.mjs';

const item = (id, template = 'student_slides', extra = {}) => ({ assignment_id: id, template, status: 'complete', day: 'Monday', title: `Title ${id}`, ...extra });
const material = (id, extra = {}) => ({ assignment_id: id, title: `Title ${id}`, version: 3, attachments: [{ type: 'slides', label: 'Google Slides' }], drafts: [], problem: null, ...extra });

const apiError = (status, code) => Object.assign(new Error(`API ${status}`), { status, code });
const readError = (error) => ({ code: error.code || '', message: `said ${error.code || 'nothing'}` });

test('only finished student materials are offered', () => {
  const items = [item('a'), item('b', 'teacher_guide'), item('c', 'worksheet', { status: 'generating' }), item(null), item('d', 'worksheet')];
  assert.deepEqual(sendable(items).map((i) => i.assignment_id), ['a', 'd']);
  assert.deepEqual(sendable(undefined), []);
  assert.equal(dayOf({ day: 'wed' }), 'Wednesday');
  assert.equal(dayOf({}), '');
});

test('each row says whether it can be sent to the chosen course', () => {
  const items = ['ready', 'sent', 'check', 'making', 'elsewhere', 'empty', 'gone'].map((id) => item(id));
  const choices = {
    drive_ready: true,
    materials: [
      material('ready'),
      material('sent', { drafts: [{ course_id: 'c1', status: 'created', url: 'https://classroom.google.com/c/1/a/2' }] }),
      material('check', { drafts: [{ course_id: 'c1', status: 'uncertain', url: null }] }),
      material('making', { drafts: [{ course_id: 'c1', status: 'creating', url: null }] }),
      material('elsewhere', { drafts: [{ course_id: 'c2', status: 'created', url: 'x' }] }),
      material('empty', { attachments: [] }),
      { assignment_id: 'gone', attachments: [], drafts: [], problem: 'Material not found.' },
    ],
  };
  const rows = Object.fromEntries(batchRows(items, choices, 'c1').map((row) => [row.id, row]));
  assert.deepEqual(Object.values(rows).map((row) => row.state), ['ready', 'sent', 'check', 'check', 'ready', 'blocked', 'blocked']);
  assert.equal(rows.sent.url, 'https://classroom.google.com/c/1/a/2');
  assert.equal(rows.ready.version, 3);
  assert.equal(rows.gone.why, 'Material not found.');
  assert.match(rows.empty.why, /no student copy/);
  assert.match(batchRows([item('empty')], { ...choices, drive_ready: false }, 'c1')[0].why, /Connect Google Drive/);
});

test('student slides start ticked; the printed sheets are not ticked in their place once those are sent', () => {
  const row = (id, template, state = 'ready') => ({ id, template, state });
  assert.deepEqual(firstTicks([row('s', 'student_slides'), row('w', 'worksheet')]), ['s']);
  assert.deepEqual(firstTicks([row('s', 'student_slides', 'sent'), row('w', 'worksheet')]), []);
  assert.deepEqual(firstTicks([row('w', 'worksheet'), row('x', 'exit_ticket', 'blocked'), row('y', 'worksheet')]), ['w', 'y']);
});

test('they are sent one at a time, in order, and a failure does not stop the rest', async () => {
  const seen = [];
  let running = 0;
  const results = await sendEach([{ id: 'a' }, { id: 'b' }, { id: 'c' }, { id: 'd' }], {
    send: async (row) => {
      running += 1;
      assert.equal(running, 1);
      await new Promise((resolve) => setTimeout(resolve, 1));
      running -= 1;
      if (row.id === 'b') throw apiError(422, 'slides_unavailable');
      if (row.id === 'c') throw apiError(409, 'draft_uncertain');
      return { status: row.id === 'd' ? 'existing' : 'created', url: `https://classroom.google.com/${row.id}` };
    },
    readError,
    report: (id, result) => seen.push(`${id}:${result.state}`),
  });
  assert.deepEqual(seen, ['a:sending', 'a:sent', 'b:sending', 'b:failed', 'c:sending', 'c:check', 'd:sending', 'd:sent']);
  assert.equal(results.b.why, 'said slides_unavailable');
  assert.equal(batchSummary(results, 4), '1 draft ready in Classroom, 1 already there, 1 to check in Classroom, 1 not sent.');
});

test('a problem every one of them would meet stops the rest', async () => {
  for (const error of [apiError(409, 'reconnect'), apiError(403, 'classroom_write_required'), apiError(401, ''), new Error('offline')]) {
    const tried = [];
    const results = await sendEach([{ id: 'a' }, { id: 'b' }], {
      send: async (row) => { tried.push(row.id); throw error; }, readError, report: () => {},
    });
    assert.deepEqual(tried, ['a']);
    assert.equal(batchSummary(results, 2), '1 not sent, 1 not tried.');
  }
  assert.equal(stopsTheRest(apiError(502, 'google_unavailable'), 'google_unavailable'), false);
});

test('the teacher can stop after the one being sent', async () => {
  let stop = false;
  const results = await sendEach([{ id: 'a' }, { id: 'b' }, { id: 'c' }], {
    send: async () => { stop = true; return { status: 'created', url: null }; }, readError, report: () => {}, stopped: () => stop,
  });
  assert.deepEqual(Object.keys(results), ['a']);
  assert.equal(batchSummary(results, 3), '1 draft ready in Classroom, 2 not tried.');
  assert.equal(batchSummary({}, 0), '');
});
