import assert from 'node:assert/strict';
import test from 'node:test';
import { outlineFor, outlinePayload, previewFormats } from '../src/lib/lessonCollection.mjs';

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
