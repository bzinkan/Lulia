import { test } from 'node:test';
import assert from 'node:assert/strict';
import { comparisonGroups, publicationLine } from '../src/lib/stateStandards.mjs';

const review = {
  status: 'ambiguous',
  conflicting_codes: ['M.8.NS.A.2', 'M.8.NS.A.3'],
  source_matches: ['M.8.EE.A.1'],
  publication: {
    matched: 3, expected: 4, missing: ['M.8.EE.A.2'], unexpected: ['NS.A.4'],
    different_wording: ['M.8.NS.A.3'], source_review: ['M.8.NS.A.2'], source_disagreements: ['M.8.NS.A.3'],
  },
};

test('a code can need several checks and retains its spelling', () => {
  const groups = comparisonGroups(review, '  ns.A.3 ');
  assert.equal(groups.length, 3);
  assert.equal(new Set(groups.map(group => group.label)).size, 3);
  for (const group of groups) assert.deepEqual(group.codes, ['M.8.NS.A.3']);
  assert.deepEqual(comparisonGroups(review, 'M.8.*'), []);
  assert.deepEqual(comparisonGroups(review, '['), []);
  assert.equal(comparisonGroups(review, '   ').length, 7);
  assert.deepEqual(comparisonGroups(review, 'ee.a.2')[0].codes, review.publication.missing);
  assert.match(comparisonGroups(review, 'EE.A.1')[0].note, /edition still needs review/i);
});

test('suppress state comparisons for uploads, mixed selections, fallbacks and unknowns', () => {
  for (const status of ['custom', 'mixed', 'national_fallback', 'unavailable', 'verified', undefined]) {
    assert.deepEqual(comparisonGroups({ ...review, status }), []);
  }
  assert.deepEqual(comparisonGroups(null), []);
});

test('only the flagged Minnesota grade receives the numbering warning', () => {
  const publication = { ...review.publication, id: 'mn-math-2007', source_review: ['8.2.4.7'] };
  assert.match(publicationLine({ ...review, publication }), /8\.2\.4\.7 against your district copy/);
  assert.doesNotMatch(publicationLine({ ...review, publication: { ...publication, source_review: [] } }), /district copy/);
});

test('incomplete comparisons retain the local warning without invented matches', () => {
  const groups = comparisonGroups({ ...review, publication: { missing: ['test'] }, conflicting_codes: [null, 'K.2', 3, ''] });
  assert.deepEqual(groups.map(g => g.codes), [['K.2']]);
  assert.deepEqual(comparisonGroups({ status: 'unverified', conflicting_codes: 'test' }), []);
});

test('explain when none of the codes line up without claiming a match or approval', () => {
  const publication = { matched: 0, expected: 2, missing: ['K.1', 'K.2'], unexpected: ['K.3'] };
  const message = publicationLine({ status: 'unverified', publication });
  assert.match(message, /0 of 2 published codes/);
  assert.match(message, /check the framework/i);
  assert.doesNotMatch(message, /statements match/i);
  assert.doesNotMatch(publicationLine(review), /check the framework/i);
  assert.equal(publicationLine({ status: 'unverified', publication: { ...publication, matched: 3 } }), '');
});

test('a national fallback can show official reference codes without assigning them', () => {
  const publication = { id: 'example', source_url: 'https://agency.gov/doc', missing: ['K.1', 'K.2'], expected: 2, matched: 0 };
  for (const status of ['national_fallback', 'unavailable']) {
    const [group] = comparisonGroups({ publication, status }, 'k.1');
    assert.deepEqual(group.codes, ['K.1']);
    assert.match(group.note, /reference only/);
    assert.deepEqual(comparisonGroups({ publication: { ...publication, source_url: 'javascript:x' }, status }), []);
  }
});
