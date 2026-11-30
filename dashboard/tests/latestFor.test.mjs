import assert from 'node:assert/strict';
import test from 'node:test';
import { latestFor } from '../src/lib/latestFor.mjs';

test('a slow answer for the class before is dropped', () => {
  const latest = latestFor();
  latest.open('math');
  const math = latest.start('math');
  assert.equal(math(), true);
  latest.open('science');
  const science = latest.start('science');
  assert.equal(math(), false);
  assert.equal(science(), true);
});

test('a reload after a save does not cross into the class opened meanwhile', () => {
  const latest = latestFor();
  latest.open('math');
  latest.open('science');
  const science = latest.start('science');
  assert.equal(latest.start('math')(), false, 'the save was for the class before');
  assert.equal(science(), true, 'and it does not stop the open class');
});

test('only the newest load of a class is shown, and coming back starts afresh', () => {
  const latest = latestFor();
  latest.open('math');
  const first = latest.start('math');
  const second = latest.start('math');
  assert.deepEqual([first(), second()], [false, true]);
  latest.open('science');
  latest.start('science');
  latest.open('math');
  assert.equal(second(), false);
});
