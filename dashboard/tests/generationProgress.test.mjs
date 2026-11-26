import assert from 'node:assert/strict';
import test from 'node:test';
import { generationDelayed, previewToggleText } from '../src/lib/generationProgress.mjs';

const now = Date.parse('2026-11-26T19:40:00Z');

test('legacy UTC assignment dates become delayed only after twenty minutes of generation', () => {
  for (const created_at of ['2026-11-26T19:20:00', '2026-11-26T19:20:00Z', '2026-11-26T14:20:00-05:00']) {
    assert.equal(generationDelayed({status: 'generating', created_at}, now), true);
  }
  for (const created_at of ['2026-11-26T19:20:01Z', 'invalid', null]) {
    assert.equal(generationDelayed({status: 'generating', created_at}, now), false);
  }
  for (const status of ['complete', 'failed']) {
    assert.equal(generationDelayed({status, created_at: '2026-11-25T10:00:00'}, now), false);
  }
});

test('only completed materials offer a saved copy from the preview strip', () => {
  for (const status of ['generating', 'failed', undefined]) {
    assert.equal(previewToggleText({status}, false), 'View status');
    assert.equal(previewToggleText({status}, true), 'Hide status');
  }
  assert.equal(previewToggleText({status: 'complete'}, false), 'View saved sheet');
  assert.equal(previewToggleText({status: 'complete', output_template_id: 'slide_deck'}, false), 'View saved slides');
});
