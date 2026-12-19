// The note under "State you teach in", at sign-up and in onboarding (Phase 204).
// It promised every teacher their state's standards. Lulia holds only some states' lists, so it now says which is true.
import test from 'node:test';
import assert from 'node:assert/strict';
import { coverageLine, publicationLine, MEANWHILE, savedWithoutStandards, standardsNote, stateLoaded } from '../src/lib/stateStandards.mjs';

const said = (note) => note.before + note.strong + note.after;
const LIVE = [{ state_code: 'OH', name: 'Ohio Learning Standards', framework_id: 'f1' }];   // what the live site answers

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
  assert.match(coverageLine({ status: 'unverified' }), /review pending/);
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

test('statement differences merit a warning even when every identifier matches', () => {
  const publication = { expected: 2, matched: 2, missing: [], unexpected: [], different_wording: ['S1'], matching_wording: 1 };
  const text = publicationLine({ publication, status: 'unverified' });
  assert.match(text, /wording differs for 1 code\./);
  assert.doesNotMatch(text, /statements match/);
  const full = { ...publication, different_wording: [], matching_wording: 2 };
  assert.match(publicationLine({ publication: full, status: 'unverified' }), /Edition review is pending/);
  assert.equal(publicationLine({ publication: full, status: 'custom' }), '');
  assert.equal(publicationLine({ publication: full, status: 'national_fallback' }), '');
});
