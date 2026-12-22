// The note under "State you teach in", at sign-up and in onboarding (Phase 204).
// It promised every teacher their state's standards. Lulia holds only some states' lists, so it now says which is true.
import test from 'node:test';
import assert from 'node:assert/strict';
import { reviewPages, stateGuidance, coverageLine, standardCheck, gradeScope, publicationDetails, publicationLine, MEANWHILE, savedWithoutStandards, standardsNote, stateLoaded } from '../src/lib/stateStandards.mjs';

const said = (note) => note.before + note.strong + note.after;
const LIVE = [{ state_code: 'OH', name: 'Ohio Learning Standards', framework_id: 'f1' }];   // what the live site answers

test('state agency, exact publication and transition guidance stay distinct', () => {
  const publication = { info_url: 'https://agency.example/math', source_url: 'https://files.example/Math.PDF?v=3#page=4',
    edition: '2024', transition: 'The next edition begins in August.', guidance_url: 'https://agency.example/timeline' };
  assert.deepEqual(publicationDetails({ status: 'unverified', publication }), {
    agency: publication.info_url, source: publication.source_url, edition: '2024', fileType: 'PDF',
    transition: publication.transition, guidance: publication.guidance_url, referenceOnly: false,
  });
  for (const status of ['national_fallback', 'unavailable']) {
    assert.equal(publicationDetails({ status, publication }).referenceOnly, true);
    assert.equal(publicationLine({ status, publication }), '');
  }
  for (const status of ['custom', 'mixed', 'unknown']) assert.equal(publicationDetails({ status, publication }), null);
});

test('show safe sources once and preserve transition text without an unsafe link', () => {
  const url = 'https://agency.example/file.xlsx';
  const source = publicationDetails({ status: 'verified', source_url: url });
  assert.equal(source.fileType, 'XLSX');
  assert.equal(publicationDetails({ status: 'unverified', source_url: url }), null);
  assert.equal(publicationDetails({ status: 'ambiguous', publication: { info_url: url, source_url: url } }).agency, '');
  const result = publicationDetails({ status: 'ambiguous', publication: { source_url: 'https://name:pwd@host.test',
    info_url: 'javascript:alert(1)', transition: 'Check dates.', guidance_url: '//host.test' } });
  assert.equal(result.transition, 'Check dates.');
  assert.deepEqual([result.source, result.agency, result.guidance], ['', '', '']);
});

test('show identifier differences without claiming conflicting statements match', () => {
  const publication = { expected: 2, matched: 2, missing: [], unexpected: [], matching_wording: 2 };
  assert.equal(publicationLine({ status: 'ambiguous', publication }), '2 of 2 published codes appear in this list.');
  assert.equal(publicationLine({ status: 'ambiguous', publication: { edition: '2023' } }), '');
});

test('grade differences preserve the printed band and unfamiliar course labels', () => {
  for (const [label, display] of [['K', 'Kindergarten'], ['grade K', 'Kindergarten'], ['K-2', 'Grades K–2'],
    ['Grades 6 to 8', 'Grades 6–8'], ['9–12', 'Grades 9–12'], [4, 'Grade 4'], ['Grade 6', 'Grade 6'],
    ['9-HigherEducation', '9-HigherEducation'], ['8-4', '8-4'], [null, 'Grade not listed']]) {
    assert.equal(gradeScope(label), display);
  }
});

test('a state is loaded only when the list says so, and unknown until there is a list', () => {
  assert.equal(stateLoaded(LIVE, 'OH'), true);
  assert.equal(stateLoaded(LIVE, 'oh'), true);
  assert.equal(stateLoaded(LIVE, 'TX'), false);
  assert.equal(stateLoaded([], 'OH'), false);                 // a site with no states loaded has none
  assert.equal(stateLoaded(null, 'TX'), null);                // still asking, or the request failed
  assert.equal(stateLoaded(undefined, 'TX'), null);
  assert.equal(stateLoaded({ states: LIVE }, 'OH'), null);    // not the list itself
  assert.equal(stateLoaded(LIVE, ''), null);
});

test('a loaded state does not promise coverage of every grade and subject', () => {
  const note = standardsNote('Ohio', true);
  assert.equal(note.strong, 'Ohio state standards');
  assert.equal(said(note), 'Lulia has Ohio state standards for some classes. Check Curriculum for your grade and subject. You can also upload your own standards.');
});

test('a teacher in a state Lulia does not have is told so, and what is used meanwhile', () => {
  const note = standardsNote('Texas', false);
  assert.equal(note.strong, 'Texas standards');
  assert.equal(said(note), "Lulia doesn't have Texas standards yet. For now, math and English use Common Core, and science "
    + 'and social studies are made from your topic and grade. You can also upload your own standards.');
  assert.doesNotMatch(said(note), /default standards will be/);
});

test('until Lulia knows, the note promises neither', () => {
  for (const unknown of [null, undefined]) {
    const text = said(standardsNote('Texas', unknown));
    assert.equal(text, 'Lulia uses Texas standards where it has them, and Common Core for math and English where it does not. '
      + 'You can also upload your own standards.');
    assert.doesNotMatch(text, /default standards will be|doesn't have/);
  }
});

test('no note offers what Lulia cannot do', () => {
  // NGSS is not loaded as a national list, and no class has a switch to national standards.
  for (const loaded of [true, false, null]) {
    assert.doesNotMatch(said(standardsNote('Ohio', loaded)), /NGSS|switch a class/i);
  }
});

test('Settings says the same thing after a state Lulia does not have is saved', () => {
  assert.equal(savedWithoutStandards('Texas'), `Saved. Lulia doesn't have Texas standards yet. For now, ${MEANWHILE}.`);
});

test('only an independently reviewed edition is presented as verified', () => {
  assert.equal(coverageLine(undefined), '');
  assert.equal(coverageLine({ status: 'unverified', key: 'AK/3/ELA' }),
    "Not yet checked against Alaska's published standards");
  assert.equal(coverageLine({ status: 'unverified', key: 'DC/K/Science' }),
    "Not yet checked against District of Columbia's published standards");
  const spot = { status: 'spot_checked', key: 'OH/5/Math', edition: '2017 Mathematics',
    source_url: 'https://education.ohio.gov/math.pdf' };
  assert.equal(coverageLine(spot), "Spot-checked against Ohio's published 2017 Mathematics");
  assert.equal(publicationDetails(spot).source, spot.source_url);
  assert.match(coverageLine({ status: 'unverified' }), /Not yet checked/);
  assert.match(coverageLine({ status: 'ambiguous' }), /conflicting/);
  assert.match(coverageLine({ status: 'national_fallback' }), /National standards/);
  assert.match(coverageLine({ status: 'custom' }), /uploaded/);
  assert.match(coverageLine({ status: 'unavailable' }), /No standards/);
  assert.equal(coverageLine({ status: 'verified', edition: '2025' }), 'Verified against the 2025 edition');
});


test('a code comparison never claims an edition review or credits national fallback', () => {
  const publication = { expected: 23, matched: 22, missing: ['7.SP.5'], unexpected: ['7.SP.4'] };
  assert.equal(publicationLine({ publication, status: 'unverified' }),
    '22 of 23 published codes appear in this list. 1 other code needs review.');
  assert.equal(publicationLine({ publication, status: 'national_fallback' }), '');
  assert.equal(publicationLine({ publication, status: 'custom' }), '');
  assert.equal(publicationLine({ publication, status: 'unavailable' }), '');
  assert.doesNotMatch(publicationLine({ publication: { ...publication, matched: 23, missing: [], unexpected: [] },
    status: 'unverified' }), /verified/i);
});

test('agency disagreement marks the affected code even when the local copy matches one publication', () => {
  const publication = { expected: 2, matched: 2, missing: [], unexpected: [], matching_wording: 2,
    source_disagreements: ['3.3.5.D'] };
  const review = { publication, status: 'unverified', code_checks: { '3.3.5.D': 'sources' } };
  assert.match(publicationLine(review), /publications disagree on 3\.3\.5\.D/);
  assert.doesNotMatch(publicationLine(review), /statements match/);
  assert.match(standardCheck(review, '3.3.5.D'), /Confirm the wording/);
  assert.equal(standardCheck(review, '3.3.5.A'), '');
  assert.equal(standardCheck({ ...review, status: 'custom' }, '3.3.5.D'), '');
  assert.equal(publicationLine({ ...review, status: 'national_fallback' }), '');
});

test('statement differences merit a warning even when every identifier matches', () => {
  const publication = { expected: 2, matched: 2, missing: [], unexpected: [], different_wording: ['S1'], matching_wording: 1 };
  const text = publicationLine({ publication, status: 'unverified' });
  assert.match(text, /wording differs for 1 code\./);
  assert.doesNotMatch(text, /statements match/);
  const full = { ...publication, different_wording: [], matching_wording: 2 };
  assert.match(publicationLine({ publication: full, status: 'unverified' }), /automated wording comparison/);
  assert.equal(publicationLine({ publication: full, status: 'custom' }), '');
  assert.equal(publicationLine({ publication: full, status: 'national_fallback' }), '');
});

test('a printed example or numbering hold prevents a clean comparison even when the text matches', () => {
  const publication = { expected: 1, matched: 1, matching_wording: 1, missing: [], unexpected: [], source_review: ['8.NS.2'] };
  const row = { status: 'unverified', publication, code_checks: { '8.NS.2': 'review' } };
  assert.match(publicationLine(row), /numbering for 8\.NS\.2/);
  assert.doesNotMatch(publicationLine(row), /statements match|publications disagree/);
  assert.match(standardCheck(row, '8.NS.2'), /state PDF/);
  assert.equal(standardCheck({ ...row, status: 'custom' }, '8.NS.2'), '');
});

test('Virginia agency guidance is separate from edition evidence, private and course selections', () => {
  const review = { status: 'ambiguous', key: 'VA/4/Math' };
  assert.match(stateGuidance(review).note, /2023 math/);
  assert.equal(publicationDetails(review), null);
  assert.match(stateGuidance({ key: 'VA/K/Science', status: 'unavailable' }).note, /2018 science/);
  assert.match(stateGuidance({ key: 'VA/10/Science', status: 'unverified' }).note, /2025 expansion/);
  for (const key of ['VA/8/ELA', 'VA/9/Math/Geometry', 'VA/13/Math', 'OH/4/Math']) {
    assert.equal(stateGuidance({ ...review, key }), null);
  }
  for (const status of ['custom', 'verified', 'mixed']) assert.equal(stateGuidance({ ...review, status }), null);
  assert.equal(stateGuidance({ ...review, publication: { source_url: 'https://example.org/test.pdf' } }), null);
});

test('page references distinguish non-objectives, later grades and inconsistent publications', () => {
  const url = 'https://agency.example/standards.pdf#page=80';
  const marker = { url, page: 9, kind: 'deferred', starts_in: '4' };
  const review = { status: 'ambiguous', code_checks: { '3.W.9': 'conflict' }, review_pages: {
    '3.W.9': { ...marker, related: 'https://agency.example/comparison.pdf#page=4' },
    'K.W.9': { ...marker, related: 'javascript:alert(1)' },
    'K.RL.8': { url, page: 3, kind: 'not_applicable' },
    'M.8.G.B.6': { url, page: 59, kind: 'geometry' },
    bad: { ...marker, page: -1 }, insecure: { ...marker, url: 'http://agency.example/a' }, other: null,
  } };
  const pages = reviewPages(review);
  assert.equal(pages.length, 4);
  assert.equal(pages[0].href, 'https://agency.example/standards.pdf#page=9');
  assert.ok(pages[0].related.endsWith('#page=4'));
  assert.equal(pages[1].related, '');
  assert.match(standardCheck(review, '3.W.9'), /Conflicting entries.*grade 3 documents differ/);
  assert.match(standardCheck(review, 'K.W.9'), /grade 4/);
  assert.match(standardCheck(review, 'K.RL.8'), /inapplicable/);
  assert.match(standardCheck(review, 'M.8.G.B.6'), /page 59/);
  for (const status of ['national_fallback', 'custom', 'verified', 'mixed', 'unavailable']) {
    assert.deepEqual(reviewPages({ ...review, status }), []);
    assert.equal(standardCheck({ ...review, status }, '3.W.9'), '');
  }
});

test('compare only distinct physical pages within the same unchecked state PDF', () => {
  const url = 'https://example.org/standards.pdf?edition=1#page=37';
  const review = { status: 'unverified', key: 'SD/6/ELA' };
  const withPage = (compare_page, link = url, status = review.status) => stateGuidance({
    ...review, status, agency_note: { note: 'Check the printed number.', url: link, compare_page },
  });
  for (const status of ['unverified', 'ambiguous']) {
    const guide = withPage(31, url, status);
    assert.equal(guide.label, 'Open PDF page 37');
    assert.equal(guide.compareUrl, 'https://example.org/standards.pdf?edition=1#page=31');
    assert.equal(guide.compareLabel, 'Compare page 31');
  }
  for (const page of [37, 0, -1, 0.5, '31', 'https://example.com', NaN, null]) {
    assert.equal(withPage(page).compareUrl, undefined);
  }
  for (const link of ['https://example.org/path', url.split('#')[0], url + '&s=0', url.replace('.pdf', '.html')]) {
    assert.equal(withPage(31, link).compareUrl, undefined);
  }
  assert.equal(withPage(31, url, 'national_fallback').compareUrl, undefined);
  assert.equal(withPage(31, 'javascript:alert(1)'), null);
  assert.equal(withPage(31, url, 'verified'), null);
});
