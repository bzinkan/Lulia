import test from 'node:test';
import assert from 'node:assert/strict';
import { referencePage, comparisonGroups } from '../src/lib/stateStandards.mjs';

const url = 'https://www.nextgenscience.org/sites/default/files/AllTopic.pdf';
const code = 'HS-LS1-1';
const publication = {
  id: 'ct-ngss-2015', source_url: url + '#intro', missing: [code], expected: 1,
  matched: 0, reference_pages: { [code]: 77, other: 2 },
};
test('PDF pages open only from a read-only list and only for a displayed code', () => {
  for (const status of ['national_fallback', 'unavailable']) {
    const review = { publication, status };
    const [visible] = comparisonGroups(review, 'ls1')[0].codes;
    assert.deepEqual(referencePage(review, visible), { href: url + '#page=77', page: 77 });
    assert.equal(referencePage(review, 'other'), null);
    for (const patch of [{ source_url: 'data:text/html,no' }, { source_url: 'https://x.invalid/file.xlsx' },
      { expected: 2 }, { matched: 1 }, { missing: null }, { reference_pages: { [code]: 0 } },
      { reference_pages: { [code]: '7' } }]) {
      assert.equal(referencePage({ ...review, publication: { ...publication, ...patch } }, code), null);
    }
  }
  for (const status of ['unverified', 'ambiguous', 'spot_checked', 'verified', 'custom']) {
    assert.equal(referencePage({ publication, status }, code), null);
  }
});
