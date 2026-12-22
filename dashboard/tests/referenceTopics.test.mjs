import test from 'node:test';
import assert from 'node:assert/strict';
import { referenceGuide, stateGuidance } from '../src/lib/stateStandards.mjs';

const ct = {
  key: 'CT/10/Science', status: 'unavailable', publication: {
    id: 'ct-ngss-2015', edition: 'NGSS (adopted 2015)',
    source_url: 'https://www.nextgenscience.org/sites/default/files/AllTopic.pdf',
    matched: 0, expected: 3, missing: ['HS-LS1-5', 'HS-LS2-5', 'HS-PS1-1'],
    reference_pages: { 'HS-LS1-5': 81, 'HS-LS2-5': 81, 'HS-PS1-1': 68 },
  },
};

test('lesson ideas find pinned high school reference pages and stay out of copy text', () => {
  for (const grade of [9, 10, 11, 12]) {
    const guide = referenceGuide({ ...ct, key: 'CT/' + grade + '/Science' }, { query: '  PHOTOSYNTHESIS ' });
    assert.equal(guide.preview.scope, 'Grades 9–12');
    assert.deepEqual(guide.groups[0].codes, ['HS-LS1-5', 'HS-LS2-5']);
    assert.equal(guide.preview.titles['HS-LS1-5'], 'Photosynthesis and energy storage');
    assert.match(guide.copyText, /Reference only/);
    assert.doesNotMatch(guide.copyText, /photosynthesis|HS-PS1/i);
  }
  assert.equal(referenceGuide(ct, { page: 68, query: 'photosynthesis' }).groups.length, 0);
  assert.equal(referenceGuide(ct, { topic: 'Physical science', query: 'photosynthesis' }).groups.length, 0);
  assert.deepEqual(referenceGuide(ct, { query: 'periodic table' }).groups[0].codes, ['HS-PS1-1']);
});

test('each Vermont class sees only the navigation titles for its grade band', () => {
  for (const [grades, band, word] of [
    [['K', 1, 2], 'K-2', 'Scarcity'], [[3, 4, 5], '3-5', 'benefits'],
    [[6, 7, 8], '6-8', 'well-being'], [[9, 10, 11, 12], '9-12', 'incentives'],
  ]) {
    const code = 'D2.ECO.1.' + band;
    for (const grade of grades) {
      const review = { status: 'unavailable', key: 'VT/' + grade + '/Social Studies',
        publication: { id: 'vt-social-2017', edition: 'C3 Framework (adopted 2017)',
          source_url: 'https://www.socialstudies.org/sites/default/files/c3/c3-framework-for-social-studies-rev0617.pdf',
          expected: 1, matched: 0, missing: [code], reference_pages: { [code]: 36 } } };
      const guide = referenceGuide(review, { query: word, pinned: [code, 'HS-LS1-5'] });
      assert.deepEqual(guide.pins, [code]);
      assert.match(guide.pinText, /PDF page 36/);
      assert.doesNotMatch(guide.pinText, /HS-LS1-5/);
      assert.equal(guide.preview.scope, 'Grades ' + band.replace('-', '–'));
      assert.deepEqual(guide.groups[0].codes, [code]);
      const mismatch = { ...review, key: grade === 'K' || grade < 3 ? 'VT/8/Social Studies' : 'VT/K/Social Studies' };
      assert.equal(referenceGuide(mismatch).preview, null);
      assert.equal(referenceGuide(mismatch, { pinned: [code] }).pinText, '');
    }
  }
});

test('only unavailable lists with a matching class, edition, code and PDF page get labels', () => {
  for (const patch of [{ status: 'national_fallback' }, { key: 'CT/8/Science' }, { key: 'CT/9/Science/Biology' },
    { key: 'VT/9/Science' }, { key: 'CT/9/Social Studies' }]) {
    assert.equal(referenceGuide({ ...ct, ...patch }).preview, null);
  }
  for (const patch of [{ edition: '2027' }, { source_url: 'https://example.org/AllTopic.pdf' },
    { reference_pages: { ...ct.publication.reference_pages, 'HS-LS2-5': 82 } },
    { expected: 1, missing: ['HS-LS1-99'], reference_pages: { 'HS-LS1-99': 81 } }]) {
    const review = { ...ct, publication: { ...ct.publication, ...patch } };
    assert.equal(referenceGuide(review).preview, null);
    assert.deepEqual(referenceGuide(review, { query: 'photosynthesis' }).groups, []);
  }
});

test('pins survive unrelated filters and copy only exact public references', () => {
  const pinned = ['HS-PS1-1', 'HS-LS1-5', 'HS-PS1-1', 'private', 'unknown'];
  const guide = referenceGuide(ct, { pinned, query: 'private search', topic: 'Life science', page: 81 });
  assert.equal(guide.copyText, '');
  assert.deepEqual(new Set(guide.pins), new Set(['HS-LS1-5', 'HS-PS1-1']));
  assert.equal(guide.pins.length, 2);
  assert.match(guide.pinText, /Reference only/);
  assert.match(guide.pinText, /HS-LS1-5 · PDF page 81/);
  assert.match(guide.pinText, /HS-PS1-1 · PDF page 68/);
  assert.doesNotMatch(guide.pinText, /HS-LS2-5|photosynthesis|private|unknown/i);
  assert.equal(referenceGuide(ct).pinText, '');
  const pair = referenceGuide(ct, { pinned: ['HS-LS1-5', 'HS-LS2-5'] });
  assert.equal(pair.pinText.split('#page=81').length, 2);
  assert.doesNotMatch(pair.pinText, /HS-PS1/);
});

test('an unrecognized edition, grade, status or page cannot reuse pins', () => {
  for (const patch of [{ key: 'CT/2/Science' }, { status: 'national_fallback' },
    { publication: { ...ct.publication, edition: 'changed' } },
    { publication: { ...ct.publication, reference_pages: { ...ct.publication.reference_pages, 'HS-LS1-5': 90 } } }]) {
    const guide = referenceGuide({ ...ct, ...patch }, { pinned: ['HS-LS1-5'] });
    assert.deepEqual(guide.pins, []);
    assert.equal(guide.pinText, '');
  }
});

test('the California request includes placeholders and never injects class or published text', () => {
  const ca = { status: 'unavailable', key: 'CA/9/Social Studies', class_name: 'secret',
    agency_note: { url: 'https://www.cde.ca.gov/example.pdf', note: 'private' } };
  const text = stateGuidance(ca).localRequest;
  assert.match(text, /\[course name\].*\[school year\]/);
  assert.doesNotMatch(text, /private|secret|https/);
  assert.equal(stateGuidance({ ...ca, key: 'CA/8/Social Studies' }).localRequest, undefined);
});
