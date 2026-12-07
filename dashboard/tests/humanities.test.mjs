import test from 'node:test';
import assert from 'node:assert/strict';
import { supportsHumanities, canMakeActivity, supportsApHistory } from '../src/lib/humanities.mjs';

test('middle and high school humanities actions respect class and document counts', () => {
  assert.ok(supportsHumanities({grade_level:'6', subject:'English Language Arts'}));
  assert.ok(supportsHumanities({grade_level:12, subject:'American History'}));
  assert.equal(supportsHumanities({grade_level:'5', subject:'ELA'}), false);
  assert.equal(supportsHumanities({grade_level:9, subject:'Physics'}), false);
  assert.ok(canMakeActivity('paired_texts', 2));
  assert.equal(canMakeActivity('paired_texts', 1), false);
  assert.ok(canMakeActivity('classroom_dbq', 1));
  assert.equal(canMakeActivity('ap_us_history_dbq', 3), false);
  assert.ok(supportsApHistory('9', 'Social Studies'));
  assert.ok(supportsApHistory(11, 'APUSH'));
  assert.equal(supportsApHistory(11, 'English Language Arts'), false);
  assert.equal(supportsApHistory(8, 'American History'), false);
});
