import assert from 'node:assert/strict';
import test from 'node:test';
import { makeReview } from '../src/components/report-share/reportEvidence.mjs';
import {
  confirmSkill, matchingPath, rankSkills, reportSkillHeadings, reviewedStandardsResult, skillOptions,
} from '../src/components/report-share/reportSkillMapping.mjs';

const canary = 'Canary Student 981012';
const privateHeading = 'A.1 Add fractions with like denominators · ' + canary;
const focus = { source: 'curriculum', current_unit_id: 'u1', units: [
  { unit_id: 'u1', name: 'November ' + canary, standards: [{ code: '4.NF.B.3' }, { code: 'Unknown ' + canary }] },
  { unit_id: 'u2', name: 'Spring', standards: [{ code: '4.NF.C.5' }] },
] };
const catalog = { class_grade: '4', state_code: 'OH', subject: 'Mathematics', standards: [
  { code: '4.NF.B.3', tier: 'state', description: 'Add and subtract fractions with like denominators.' },
  { code: '4.NF.C.5', tier: 'state', description: 'Express fractions with denominator 10 as equivalent fractions with denominator 100.' },
] };
const options = skillOptions(focus, catalog);

test('source headings stay local and are offered once for confidently observed evidence', () => {
  const rows = [{ cells: [{ sourceHeading: privateHeading, status: 'observed' }, { sourceHeading: 'unclear', status: 'pending' }] }];
  const aggregates = [{ sourceHeading: privateHeading }, { sourceHeading: 'ambiguous', conflict: true }];
  assert.deepEqual(reportSkillHeadings({ rows, aggregates }), [privateHeading]);
});

test('the local suggestions prioritize a relevant standard in the current class unit', () => {
  assert.equal(rankSkills(privateHeading, options)[0].id, 'standard:4.NF.B.3');
  assert.equal(options.some(option => option.id.includes('Unknown')), false);
  assert.ok(options.some(option => option.id === 'skill:fraction-operations'));
});

test('only a selected canonical code or known topic and safe class metadata reach the matcher', () => {
  assert.equal(matchingPath(privateHeading, options, catalog), null);
  assert.equal(matchingPath('standard:A.1', options, catalog), null);
  const url = new URL(matchingPath('standard:4.NF.B.3', options, catalog), 'https://lulia.test');
  assert.deepEqual(Object.fromEntries(url.searchParams), { topic: '4.NF.B.3', grade: '4', subject: 'Math', state_code: 'OH' });
  assert.equal(url.search.includes('Canary'), false);
  assert.equal(new URL(matchingPath('skill:fraction-operations', options, catalog), url).searchParams.get('topic'), 'Fraction operations');
  for (const field of ['class_grade', 'subject', 'state_code']) {
    assert.equal(matchingPath('skill:fraction-operations', options, { ...catalog, [field]: canary }), null);
  }
});

test('a confirmed mapping carries only an instructional label and the selected action', () => {
  const a = confirmSkill('standard:4.NF.B.3', 'model', options);
  const b = confirmSkill('standard:4.NF.B.3', 'exit-ticket', options);
  assert.equal(a.label, '4.NF.B.3');
  assert.equal(JSON.stringify(a).includes('Canary'), false);
  assert.notEqual(a.action, b.action);
  assert.match(b.action, /exit ticket/i);
  assert.equal(confirmSkill('standard:' + privateHeading, 'model', options), null);
  assert.equal(confirmSkill(a.id, canary, options), null);
});

test('only published matches enter the options and duplicate codes retain their unit association', () => {
  const matches = [
    { code: '4.NF.B.3', tier: 'state', description: 'Duplicate' },
    { code: '4.MD.A.2', tier: 'national', description: 'Measurement problems' },
    { code: 'STUDENT.123', tier: 'custom', description: canary },
  ];
  const choices = skillOptions(focus, catalog, matches);
  assert.equal(choices.filter(choice => choice.id === 'standard:4.NF.B.3').length, 1);
  assert.ok(choices.some(choice => choice.id === 'standard:4.MD.A.2'));
  assert.equal(choices.some(choice => choice.id === 'standard:STUDENT.123'), false);
});

test('adjacent-grade and national lookup results keep the teacher note and selection context through confirmation', () => {
  for (const [fallback, tier, framework, expected] of [
    [{ used: 'adjacent_grade', grade: '5', used_grade: '4' }, 'state', 'Ohio Learning Standards', 'Nearby grade · Grade 4 · Ohio Learning Standards'],
    [{ used: 'national', grade: '5', framework: 'Common Core' }, 'national', 'Common Core', 'National match · Grade 5 · Common Core'],
  ]) {
    const note = 'The original scope had no match for the reviewed topic.';
    const lookup = reviewedStandardsResult({ note, fallback, matches: [
      { code: '4.NF.B.3', tier, framework_name: framework },
    ] });
    assert.equal(lookup.note, note);
    const choices = skillOptions(focus, catalog, lookup.matches);
    const selected = choices.find(option => option.id === 'standard:4.NF.B.3');
    assert.equal(selected.group, 'Current unit');
    assert.equal(selected.matchContext, expected);
    const confirmed = confirmSkill(selected.id, 'model', choices);
    assert.equal(confirmed.matchContext, expected);
    assert.equal(confirmed.label, '4.NF.B.3');
    assert.equal(confirmed.action.includes(framework), false);
  }
});

test('an out-of-catalog integer heading maps to a published current-unit standard even without a profile state', () => {
  const heading = 'A.1 Order positive integers';
  const noState = { class_grade: '6', subject: 'Mathematics', state_code: null, standards: [], state_units: [] };
  const curriculum = { source: 'curriculum', current_unit_id: 'n', units: [
    { unit_id: 'n', name: 'Number system', standards: [
      { code: '6.NS.C.6', tier: 'national', description: 'Extend number line diagrams to represent rational numbers.' },
      { code: '6.NS.C.7', tier: 'national', description: 'Understand ordering and absolute value of rational numbers.' },
      { code: 'PRIVATE.9', tier: 'custom', description: canary },
    ] },
  ] };
  const choices = skillOptions(curriculum, noState);
  assert.equal(rankSkills(heading, choices)[0].id, 'standard:6.NS.C.7');
  assert.equal(choices.some(option => option.id === 'standard:PRIVATE.9'), false);
  assert.equal(matchingPath('standard:6.NS.C.7', choices, noState), null);
  const mapping = confirmSkill('standard:6.NS.C.7', 'exit-ticket', choices);
  const cell = { sourceHeading: heading, status: 'observed', type: 'smartscore', value: 40, maximum: 100 };
  const rows = Array.from({ length: 5 }, (_, i) => ({ id: String(i), label: canary + i, cells: [cell] }));
  const evidence = { rows, aggregates: [], context: { source: 'IXL', name: 'Score Grid', classTotal: 5 } };
  const review = makeReview(evidence, { skillMappings: { [heading]: mapping }, target: 80, classSize: 5 });
  assert.match(review.summary, /6\.NS\.C\.7.*exit ticket/);
  assert.equal(review.summary.includes(heading) || review.summary.includes(canary), false);
  assert.equal(review.growth.length, 5);
});
