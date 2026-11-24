import test from 'node:test';
import assert from 'node:assert/strict';
import { reviewGooglePacing } from '../src/components/curriculum/googlePacingDraft.mjs';

test('Google pacing review preserves matched lesson ids, progress, and reference links', () => {
  const map = {
    revision: 5, program: 'Math', edition: '2026',
    units: [{ id: 'unit', name: 'Ratios', lessons: [
      { id: 'same', title: 'Equivalent ratios', objective: 'Practice', periods: 1, hmh_url: 'https://hmhco.com/resource' },
      { id: 'left', title: 'Prior lesson', objective: '', periods: 1 },
    ] }],
  };
  const imported = [{ name: 'Ratios', lessons: [
    { title: 'Equivalent ratios', objective: 'Use a ratio table', periods: 2 },
    { title: 'Percent', objective: 'Explain percent', periods: 1 },
  ] }];
  let key = 0;
  const result = reviewGooglePacing(map, imported, () => String(++key));
  assert.equal(result.draft.revision, 5);
  assert.equal(result.draft.units[0].id, 'unit');
  assert.equal(result.draft.units[0].lessons[0].id, 'same');
  assert.equal(result.draft.units[0].lessons[0].hmh_url, 'https://hmhco.com/resource');
  assert.equal(result.draft.units[0].lessons[1].id, undefined);
  assert.deepEqual(result.counts, { added: 1, updated: 1, archived: 1 });
});

test('repeated lesson titles never guess which progress record to reuse', () => {
  const unit = { id: 'u', name: 'Rounding', lessons: [{ id: 'a', title: 'Intro' }, { id: 'b', title: 'Intro' }] };
  const result = reviewGooglePacing({ units: [unit] }, [{ name: 'Rounding', lessons: [{ title: 'Intro' }] }], () => 'key');
  assert.equal(result.draft.units[0].lessons[0].id, undefined);
  assert.deepEqual(result.counts, { added: 1, updated: 0, archived: 2 });
});
