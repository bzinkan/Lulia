import test from 'node:test';
import assert from 'node:assert/strict';
import { referencePage, comparisonGroups, referenceGuide, stateGuidance } from '../src/lib/stateStandards.mjs';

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

test('read-only state references support topic searches without guessing unknown codes', () => {
  for (const [id, sample, term] of [
    ['ct-ngss-2015', 'HS-ESS3-2', 'earth'], ['ct-ngss-2015', 'HS-ETS1-1', 'engineering'],
    ['vt-social-2017', 'D2.HIS.4.K-2', 'history'], ['or-social-2024', 'K.G.GR.2', 'Geography'],
  ]) {
    const source = { ...publication, id, expected: 2, missing: [sample, 'Other'], reference_pages: { [sample]: 12 } };
    const review = { publication: source, status: 'unavailable' };
    assert.deepEqual(comparisonGroups(review, term)[0].codes, [sample]);
    assert.equal(comparisonGroups(review, term)[0].note.includes('reference only'), true);
    assert.deepEqual(comparisonGroups(review).flatMap(x => x.codes), [sample, 'Other']);
    assert.deepEqual(comparisonGroups({ ...review, publication: { ...source, id: 'unsupported' } }, term), []);
    assert.deepEqual(comparisonGroups({ ...review, status: 'custom' }, term), []);
  }
});

test('topic and page filters narrow read-only codes without removing other ways to find them', () => {
  const source = { ...publication, expected: 4, missing: [code, 'HS-LS1-2', 'HS-PS1-1', 'HS-LS2-1'],
    reference_pages: { [code]: 77, 'HS-LS1-2': 77, 'HS-PS1-1': 6, 'HS-LS2-1': 102, extra: 1 } };
  for (const status of ['unavailable', 'national_fallback']) {
    const review = { status, publication: source };
    const all = referenceGuide(review);
    assert.equal(all.total, 4);
    assert.deepEqual(all.topics, [{ label: 'Life science', count: 3 }, { label: 'Physical science', count: 1 }]);
    assert.deepEqual(all.pages, [6, 77, 102]);
    const guide = referenceGuide(review, { topic: 'Life science', page: 77, query: 's1-2' });
    assert.deepEqual(guide.pages, [77, 102]);
    assert.deepEqual(guide.groups, [{ label: 'Life science', codes: ['HS-LS1-2'] }]);
    assert.deepEqual(guide.topics, all.topics);
    assert.deepEqual(referenceGuide(review, { topic: 'Life science', query: 'physical' }).groups, []);
    assert.deepEqual(referenceGuide(review, { page: 6 }).groups[0].codes, ['HS-PS1-1']);
    assert.deepEqual(referenceGuide(review, { page: 1 }).groups, []);
    assert.equal(referenceGuide(review).total, 4);
  }
});

test('page navigation stays off unsupported, partial, duplicate and selectable lists', () => {
  for (const status of ['ambiguous', 'unverified', 'verified', 'spot_checked', 'custom', 'mixed']) {
    assert.equal(referenceGuide({ status, publication }), null);
  }
  for (const patch of [{ reference_pages: {} }, { matched: 1 }, { expected: 2, missing: [code, code] },
    { source_url: 'https://agency.example/standards.xlsx' }, { id: 'unknown' }]) {
    assert.equal(referenceGuide({ status: 'unavailable', publication: { ...publication, ...patch } }), null);
  }
});

test('the local elective route is specific to the missing California ninth grade list', () => {
  const review = { status: 'unavailable', key: 'CA/9/Social Studies',
    agency_note: { url: 'https://www.cde.ca.gov/example.pdf', note: 'Check the selected local elective.' } };
  assert.equal(stateGuidance(review).localList, '/curriculum?tab=own');
  for (const patch of [{ status: 'unverified' }, { key: 'CA/9/ELA' }, { key: 'CA/10/Social Studies' },
    { key: 'CA/9/Social Studies/History' }, { key: 'VT/9/Social Studies' }, { publication }]) {
    assert.equal(stateGuidance({ ...review, ...patch })?.localList, undefined);
  }
});

test('read-only topics follow the PDF, then numeric order within each page', () => {
  const missing = ['D2.HIS.10.K-2', 'D2.HIS.2.K-2', 'D2.HIS.1.K-2'];
  const source = { ...publication, id: 'vt-social-2017', missing, expected: 3,
    reference_pages: { [missing[0]]: 46, [missing[1]]: 46, [missing[2]]: 47 } };
  const guide = referenceGuide({ status: 'unavailable', publication: source });
  assert.deepEqual(guide.groups[0].codes, [missing[1], missing[0], missing[2]]);
  assert.equal(missing[0], 'D2.HIS.10.K-2');
});

test('copy text credits only the displayed topic, codes and PDF pages', () => {
  const source = { ...publication, missing: ['HS-LS1-2', 'HS-LS1-1', 'HS-LS2-3', 'HS-PS2-4'], expected: 4,
    edition: 'private edition', reference_pages: { 'HS-LS1-1': 77, 'HS-LS1-2': 77, 'HS-LS2-3': 80, 'HS-PS2-4': 72 } };
  const review = { key: 'CT/11/Science', publication: source, status: 'unavailable', class_name: 'private class' };
  const text = referenceGuide(review, { topic: 'Life science', page: 77, query: 'ls1' }).copyText;
  assert.match(text, /Reference only/);
  assert.match(text, /Connecticut.*Next Generation Science Standards/);
  assert.match(text, /Life science/);
  assert.match(text, /HS-LS1-1, HS-LS1-2/);
  assert.equal(text.split(url + '#page=77').length, 2);
  assert.doesNotMatch(text, /HS-LS2|HS-PS2|private|#intro/);
  assert.equal(referenceGuide(review, { query: 'private search' }).copyText, '');
  for (const patch of [{ key: 'VT/11/Social Studies' }, { key: 'CT/8/Science' }, { status: 'national_fallback' }]) {
    assert.equal(referenceGuide({ ...review, ...patch }).copyText, '');
  }
  for (const patch of [{ source_url: url + '?token=private' }, { source_url: 'https://example.org/other.pdf' },
    { missing: ['HS-LS1-1', 'HS-LS1-2', 'HS-LS2-3', 'private'], reference_pages: { ...source.reference_pages, private: 21 } }]) {
    assert.equal(referenceGuide({ ...review, publication: { ...source, ...patch } }).copyText, '');
  }
});

test('Vermont copy text stays within the published band and excludes unrecognized text', () => {
  const source = { ...publication, id: 'vt-social-2017',
    source_url: 'https://www.socialstudies.org/sites/default/files/c3/c3-framework-for-social-studies-rev0617.pdf' };
  const copy = code => referenceGuide({ status: 'unavailable', key: 'VT/K/Social Studies',
    publication: { ...source, missing: [code], reference_pages: { [code]: 46 } } }).copyText;
  assert.match(copy('D2.HIS.1.K-2'), /Vermont.*C3 Framework/);
  assert.match(copy('D2.HIS.1.K-2'), /History/);
  assert.equal(copy('D2.HIS.1.3-5'), '');
  assert.equal(copy('D2.HIS.1.K-2\nprivate'), '');
});
