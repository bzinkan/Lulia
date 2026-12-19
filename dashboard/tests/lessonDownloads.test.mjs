import { test } from 'node:test';
import assert from 'node:assert/strict';
import { packEndpoint, packContents, packName, packError, packReviewDays } from '../src/lib/lessonDownloads.mjs';

test('teacher review keeps identical formats separate across days and preserves instructions', () => {
  const labels = ['Thursday · worksheet', 'Friday · worksheet', 'Thursday · exit ticket', 'Friday · worksheet', 'Quiz'];
  const info = {review_materials: labels, review_cues: { [labels[1]]: 'Review question 2.', private: 'Never include' }};
  const groups = packReviewDays(info);
  assert.deepEqual(groups.map(g => g.day), ['Thursday', 'Friday', 'Other materials']);
  assert.deepEqual(groups[0].items.map(i => i.name), ['worksheet', 'exit ticket']);
  assert.equal(groups[0].items[0].cue, '');
  assert.deepEqual(groups[1].items, [{ label: labels[1], name: 'worksheet', cue: 'Review question 2.' }]);
  assert.equal(groups[2].items[0].label, 'Quiz');
  assert.doesNotMatch(JSON.stringify(groups), /private|Never include/);
  assert.deepEqual(packReviewDays({support_copies: 2}), []);
});

test('a download is bound to the selected class and checked revision', () => {
  const rev = 'af'.repeat(32);
  assert.equal(packEndpoint('plan', 'a'), '/api/v1/next-week/plan/downloads?class_id=a');
  assert.equal(packEndpoint('plan', 'a', 'teacher', rev),
    '/api/v1/next-week/plan/downloads/teacher.zip?class_id=a&revision=' + rev);
  assert.equal(packEndpoint('plan', 'b', 'class', rev),
    '/api/v1/next-week/plan/downloads/class.zip?class_id=b&revision=' + rev);
  assert.throws(() => packEndpoint('plan', '', 'class', rev));
  assert.throws(() => packEndpoint('plan', 'a', 'student', rev));
  assert.throws(() => packEndpoint('plan', 'a', 'class', ''));
  assert.equal(packName('teacher', '2026-12-14'), 'lulia-2026-12-14-private-teacher-kit.zip');
  assert.equal(packName('class', '../unexpected'), 'lulia-class-files.zip');
});

test('public contents do not advertise private files or names', () => {
  const contents = packContents({ class_files: 3, handouts: 1, response_slides: 1, teaching_slides: 1,
    keys: 2, guides: 1, support_copies: 1, profile: 'private' });
  assert.equal(contents.class, '1 PDF · 1 teaching deck · 1 student response deck');
  assert.match(contents.teacher, /Editable plan · 1 guide · 2 keys or filled copies · 1 separate support copy/);
  assert.doesNotMatch(contents.teacher, /private/);
});

test('only controlled conflict messages reach the teacher', () => {
  assert.equal(packError({ status: 409, message: 'API 409: {"message":"Review the key."}' }), 'Review the key.');
  assert.doesNotMatch(packError({ status: 500, message: 'secret' }), /secret/);
  assert.doesNotMatch(packError({ status: 409, message: 'API 409: secret' }), /secret/);
});
