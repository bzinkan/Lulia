import assert from 'node:assert/strict';
import test from 'node:test';
import { lessonEvidence, measurementPreview, outlineFor, outlinePayload, previewFormats, coreFor, versionTargets, versionPayload } from '../src/lib/lessonCollection.mjs';

test('day preview compares all rectangles at one scale and never saves a derived drawing', () => {
  const rectangles = [{ name: 'Court', columns: 8, rows: 4 }, { name: 'Rink', columns: 5, rows: 20 }];
  const record = [['Width (m)', 'Name', 'Length (m)'], [4, 'Court', '8.0'], [20, 'Rink', 5]];
  const day = { lesson_connections: { record }, measurement_preview: { unit: 'm', rectangles } };
  assert.deepEqual(measurementPreview(day), { rectangles, cell: 9, unit: 'm' });
  assert.equal('measurement_preview' in outlinePayload(outlineFor(day), 1), false);
  assert.equal(measurementPreview({ lesson_connections: { record } }), null);
  for (const change of [[], rectangles.slice(1), rectangles.slice().reverse(), [null, ...rectangles.slice(1)],
    ...[{ rows: 2 }, { columns: 21 }, { columns: 8.2 }, { name: 'Rink' }, { name: undefined }]
      .map(override => [{ ...rectangles[0], ...override }, rectangles[1]])]) {
    assert.equal(measurementPreview({ ...day, measurement_preview: { unit: 'm', rectangles: change } }), null);
  }
  assert.equal(measurementPreview({ ...day, measurement_preview: { unit: 'miles', rectangles } }), null);
  assert.equal(measurementPreview({ measurement_preview: day.measurement_preview }), null);
});

test('lesson evidence preserves zero and units but stays out of outline edits', () => {
  const record = [['Minutes', 'Distance (m)'], [0, 0], [1, 2.5], [2, '5.00']];
  const day = { lesson_connections: { record, caption: 'Motion trial' } };
  assert.deepEqual(lessonEvidence(day), { caption: 'Motion trial', headings: record[0], rows: record.slice(1) });
  assert.equal(lessonEvidence({ lesson_connections: { record } }).caption, 'Lesson data');
  const edit = outlinePayload(outlineFor(day), 2);
  assert.equal('record' in edit || 'caption' in edit, false);
});

test('missing or malformed evidence never produces a partial table', () => {
  const headings = ['Day', 'Minutes'];
  for (const record of [null, [], [headings], [headings, [1]], [headings, [1, null]],
    [[1, 2], [1, 2]], [['A', ' '], [1, 2]], [headings, [1, Infinity]], [headings, [1, {}]],
    [headings, ...Array(9).fill([1, 2])], [Array(6).fill('A'), Array(6).fill(0)]]) {
    assert.equal(lessonEvidence({ lesson_connections: { record } }), null);
  }
});

test('an edit includes approved inputs only, with the open revision and no empty terms', () => {
  const day = { learning_objectives: ['I can compare rates.'], lesson_connections: {
    terms: ['rate', 'unit'], evidence: 'Compare like units.', private: 'omitted',
  }, collection_additions: ['task_cards', 'unknown'] };
  const edit = outlineFor(day);
  edit.terms = 'rate, unit rate, ';
  edit.objectives.push('');
  edit.additions.push('study_guide');
  assert.deepEqual(outlinePayload(edit, 3), {
    revision: 3, objectives: ['I can compare rates.'], terms: ['rate', 'unit rate'],
    evidence: 'Compare like units.', example: '', fact: '', visual: '', source: '',
    additions: ['task_cards', 'study_guide'],
  });
  assert.deepEqual(day.collection_additions, ['task_cards', 'unknown']);
  assert.deepEqual(day.learning_objectives, ['I can compare rates.']);
});

test('live preview removes unchecked add-ons and keeps existing formats once', () => {
  const day = { work_orders: [
    { output_template_id: 'worksheet' }, { output_template_id: 'homework_packet' },
    { output_template_id: 'task_cards', config: { collection_item: 'task_cards' } },
  ] };
  assert.deepEqual(previewFormats(day, ['vocab_cards', 'homework_packet']), ['worksheet', 'homework_packet', 'vocab_cards']);
  assert.deepEqual(outlinePayload(outlineFor({}), undefined).terms, []);
});

test('independent quiz, teaching slides, guided notes and support copies match selected days', () => {
  const orders = ['worksheet', 'exit_ticket', 'student_slides', 'slide_deck', 'key_terms']
    .map(output_template_id => ({ output_template_id, config: ['slide_deck', 'key_terms'].includes(output_template_id)
      ? { collection_item: output_template_id } : {} }));
  const days = ['mon', 'tue'].map(day => ({ day, work_orders: orders }));
  assert.deepEqual(coreFor(days[0]), ['worksheet', 'student_slides', 'exit_ticket']);
  assert.deepEqual(previewFormats(days[0], ['slide_deck', 'key_terms'], ['worksheet', 'quiz_test', 'exit_ticket']),
    ['worksheet', 'quiz_test', 'exit_ticket', 'slide_deck', 'key_terms']);
  const plan = { day_shape: { by_lesson: true }, humanities_days: { tue: {} } };
  const available = versionTargets(days, plan);
  assert.deepEqual(available.map(x => x.id), ['mon/worksheet', 'mon/exit_ticket', 'mon/student_slides']);
  assert.deepEqual(versionTargets(days, { ...plan, reader_lesson_date: '2026-12-14' }), []);
  assert.deepEqual(versionPayload(available, { 'mon/worksheet': ['ell_beginner', 'unknown', 'ell_beginner'],
    'mon/slide_deck': ['ell_intermediate'], 'tue/worksheet': ['ell_beginner'] }),
  [{ day: 'mon', template: 'worksheet', profiles: ['ell_beginner'] }]);
});
