import assert from 'node:assert/strict';
import test from 'node:test';
import { createPacingDraft, moveEntry, pacingSaveBody } from '../src/components/curriculum/pacingDraft.mjs';

test('editing and reordering keeps saved lesson identity and leaves progress to its own endpoint', () => {
  const saved = {
    revision: 3,
    program: 'Math',
    edition: 'Current',
    units: [{
      id: 'unit-a',
      name: 'Fractions',
      lessons: [
        { id: 'lesson-a', title: 'Model division', objective: 'Draw a model', periods: 2, target_standards: ['6.NS.1'], periods_taught: 1, status: 'pending' },
        { id: 'lesson-b', title: 'Explain division', objective: 'Explain the quotient', periods: 1, target_standards: ['6.NS.1'], status: 'completed' },
      ],
    }],
  };
  const draft = createPacingDraft(saved, () => 'unused');
  const originalFirst = draft.units[0].lessons[0];
  draft.units[0].lessons = moveEntry(draft.units[0].lessons, 0, 1);
  originalFirst.archived = true;
  originalFirst.review_standards = ' 5.NF.4a, 5.NBT.7 ';
  const payload = pacingSaveBody(draft);
  assert.equal(payload.revision, 3);
  assert.deepEqual(payload.units[0].lessons.map(lesson => lesson.id), ['lesson-b', 'lesson-a']);
  assert.equal(payload.units[0].lessons[1].archived, true);
  assert.deepEqual(payload.units[0].lessons[1].review_standards, ['5.NF.4a', '5.NBT.7']);
  assert.equal('periods_taught' in payload.units[0].lessons[1], false);
  assert.equal(saved.units[0].lessons[0].archived, undefined);
});

test('starter CSV draft sends lesson values without client-only IDs', () => {
  let sequence = 0;
  const draft = createPacingDraft({
    revision: 0, program: 'Science', edition: 'School guide',
    units: [{ id: 'preview-unit', name: 'Cells', lessons: [
      { id: 'preview-lesson', title: 'Microscope lab', objective: 'Record an observation', periods: 3, target_standards: ['6.LS.1'], kind: 'lesson' },
    ] }],
  }, () => `new-${sequence++}`, { imported: true });
  assert.equal(draft.units[0].lessons[0].draftKey, 'new-1');
  assert.deepEqual(pacingSaveBody(draft).units, [{ name: 'Cells', lessons: [{
    title: 'Microscope lab', objective: 'Record an observation', periods: 3,
    target_standards: ['6.LS.1'], review_standards: [], hmh_url: null, kind: 'lesson', archived: false,
  }] }]);
});
