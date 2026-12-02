import assert from 'node:assert/strict';
import test from 'node:test';
import { generationDelayed, generationMessage, generationReadFailure, previewToggleText } from '../src/lib/generationProgress.mjs';

const now = Date.parse('2026-11-26T19:40:00Z');

test('legacy UTC assignment dates become delayed only after five minutes of generation', () => {
  for (const created_at of ['2026-11-26T19:35:00', '2026-11-26T19:35:00Z', '2026-11-26T14:35:00-05:00']) {
    assert.equal(generationDelayed({status: 'generating', created_at}, now), true);
  }
  for (const created_at of ['2026-11-26T19:35:01Z', 'invalid', null]) {
    assert.equal(generationDelayed({status: 'generating', created_at}, now), false);
  }
  assert.equal(generationDelayed({status:'generating', created_at:'2026-11-26T19:39:00Z',
    generation_started_at:'2026-11-26T19:35:00Z'}, now), true);
  for (const status of ['complete', 'failed']) {
    assert.equal(generationDelayed({status, created_at: '2026-11-25T10:00:00'}, now), false);
  }
});

test('only completed materials offer a saved copy from the preview strip', () => {
  for (const status of ['generating', 'failed', 'unavailable', undefined]) {
    assert.equal(previewToggleText({status}, false), 'View status');
    assert.equal(previewToggleText({status}, true), 'Hide status');
  }
  assert.equal(previewToggleText({status: 'complete'}, false), 'View saved sheet');
  assert.equal(previewToggleText({status: 'complete', output_template_id: 'slide_deck'}, false), 'View saved slides');
  assert.equal(previewToggleText({status: 'complete', output_template_id: 'worksheet', delivery: 'student_slides'}, true), 'Hide slides');
});

test('saved creation turns keep class facts, standards, notes and scope while removing their obsolete estimate', () => {
  const facts = 'a worksheet on water cycles (5.ESS.1), 8 questions. Grade 5 Science; use diagrams.';
  const text = 'Making ' + facts + ' About a minute; it will show up on the right.';
  assert.equal(generationMessage({role:'lulia',kind:'make',artifact_id:'sheet',text}), 'Requested ' + facts);
  for (const message of [{role:'teacher',kind:'make'}, {role:'lulia',kind:'info'}]) {
    assert.equal(generationMessage({...message,artifact_id:'sheet',text}),text);
  }
  assert.equal(generationMessage({role:'lulia',kind:'make',artifact_id:'sheet',text:'Requested ' + facts}), 'Requested ' + facts);
});

test('losing access replaces a cached preview with a status-only record and never retries automatically', () => {
  for (const status of [401,403,404,410]) {
    const failure = generationReadFailure({status}, 'sheet-id', true);
    assert.equal(failure.retryAfterMs, null);
    assert.deepEqual(Object.keys(failure.unavailable).sort(), ['assignment_id','error','status']);
    assert.equal(failure.unavailable.assignment_id, 'sheet-id');
    assert.equal(failure.unavailable.status, 'unavailable');
    assert.ok(failure.unavailable.error);
  }
});

test('only transient failures of active generation schedule another read', () => {
  for (const status of [undefined,408,429,500,503]) {
    assert.equal(generationReadFailure({status}, 'sheet-id', true).retryAfterMs, 30000);
    assert.equal(generationReadFailure({status}, 'sheet-id', false).retryAfterMs, null);
  }
  for (const status of [400,405,422]) {
    assert.deepEqual(generationReadFailure({status}, 'sheet-id', true), {unavailable:null,retryAfterMs:null});
  }
});
