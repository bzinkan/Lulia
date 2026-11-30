import test from 'node:test';
import assert from 'node:assert/strict';
import { fitted, guideForDay, turnFor, turned } from '../src/lib/boardPictures.mjs';

test('turning stays inside the pages there are', () => {
  assert.equal(turned(0, 1, 7), 1);
  assert.equal(turned(6, 1, 7), 6);
  assert.equal(turned(0, -1, 7), 0);
  assert.equal(turned(3, 1, 0), 0);      // the pictures are not there yet
});

test('the arrow keys and a clicker turn the pictures, and nothing else does', () => {
  assert.deepEqual(['ArrowRight', 'PageDown', ' '].map(turnFor), [1, 1, 1]);
  assert.deepEqual(['ArrowLeft', 'PageUp'].map(turnFor), [-1, -1]);
  assert.deepEqual(['a', 'Tab', 'Escape'].map(turnFor), [0, 0, 0]);
});

test('a picture is as large as the space allows without being cut off', () => {
  assert.equal(fitted(1920, 1080, 1280, 720), 1.5);
  assert.equal(fitted(640, 720, 1280, 720), 0.5);
  assert.equal(fitted(0, 720, 1280, 720), 0);
});

test("a day's finished guide is the one shown on its board", () => {
  const pack = [
    { day: 'mon', template: 'worksheet', status: 'complete', assignment_id: 'w' },
    { day: 'Monday', template: 'teacher_guide', status: 'complete', assignment_id: 'g' },
    { day: 'tue', template: 'teacher_guide', status: 'generating', assignment_id: 'h' },
  ];
  assert.equal(guideForDay(pack, 'mon'), 'g');
  assert.equal(guideForDay(pack, 'tue'), null);
  assert.equal(guideForDay(undefined, 'mon'), null);
});
