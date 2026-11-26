import assert from 'node:assert/strict';
import test from 'node:test';
import { parseReportExport } from '../src/components/report-share/reportImport.mjs';
import { learnersInClass, practiceForLearner, reviewedPractice } from '../src/components/report-share/studentPractice.mjs';

const studentId = '11111111-1111-4111-8111-111111111111';

test('a dated baseline keeps just the reviewed item, own measurement, period and target', () => {
  const plan = {provider:'ixl',student_id:studentId,skill:'Comparing fractions',practice_ref:'A7B',evidence_kind:'export'};
  const baseline = {item:'B.2 Compare fractions · Grade 5 · Math',score:0,target:80,date_from:'2026-09-01',date_to:'2026-09-30'};
  assert.deepEqual(reviewedPractice({...plan,baseline:{...baseline,raw:'Private Learner'}}).baseline,baseline);
  for (const overrides of [{item:'Private Learner Math'}, {score:null}, {score:80.5}, {target:101}, {date_to:'2026-09-31'}]) {
    assert.equal(reviewedPractice({...plan,baseline:{...baseline,...overrides}},['Private Learner']),null);
  }
  const input = ['Grade: 5,Subject: Math','Skill,Test Person','B.2 Compare fractions,42'].join('\n');
  const report = parseReportExport('ixl',input);
  const learner = learnersInClass(report,'')[0];
  assert.equal(practiceForLearner(learner,false,80,false,report.filters).recommended.item,baseline.item);
});

test('an IXL grid ranks one selected learner by recorded SmartScore and excludes duplicate student columns', () => {
  const report = parseReportExport('ixl', 'Skill,Casey Rae,Morgan Ray,Morgan Ray\nA.1 Place value,95,60,77\nB.2 Compare fractions,48,45,\nC.1 Ratios,,65,73');
  const people = learnersInClass(report, '');
  assert.equal(people.length, 2);
  const learner = people.find(x => x.label === 'Casey Rae');
  const result = practiceForLearner(learner, report.dated, 80);
  assert.deepEqual(result.recommended, {item:'B.2 Compare fractions', skill:'Comparing fractions', score:48, date:''});
  assert.equal(result.items.length, 2);
  assert.equal(result.unscored, 1);
  assert.equal(people.find(x => x.label === 'Morgan Ray').ambiguous, true);
});

test('Quill uses the selected ID and class, skips ambiguous dates and preserves an older latest scored day', () => {
  const lines = ['Class,Student Name,Student ID,Completed Date,Activity,Score',
    'Blue,Morgan Ray,101,11/1/2026,Commas,15%', 'Blue,Morgan Ray,101,11/5/2026,Commas,65%',
    'Blue,Morgan Ray,101,11/7/2026,Commas,Completed', 'Blue,Morgan Ray,101,11/1/2026,Transitions,54%',
    'Blue,Morgan Ray,101,11/1/2026,Transitions,80%', 'Blue,Morgan Ray,101,,Verb tense,12%',
    'Blue,Morgan Ray,202,11/1/2026,Commas,98%', 'Green,Morgan Ray,101,11/5/2026,Commas,100%'];
  const report = parseReportExport('quill', lines.join('\n'));
  const people = learnersInClass(report, 'Blue');
  assert.equal(people.length, 2);
  const learner = people.find(p => p.label.includes('101'));
  const result = practiceForLearner(learner, true, 80);
  assert.equal(result.recommended.item, 'Commas');
  assert.equal(result.recommended.skill, 'Punctuation');
  assert.equal(result.recommended.score, 65);
  assert.equal(result.recommended.date, '2026-11-05');
  assert.equal(result.ambiguous, 1);
  assert.equal(result.invalidDate, 1);
  assert.equal(practiceForLearner(people.find(p => p !== learner), true, 80).recommended, null);
});

test('mixed or conflicting source identities cannot produce an individual recommendation', () => {
  const csv = ['Class,Student Name,Student ID,Completed Date,Activity,Score',
    'Blue,Morgan Ray,101,11/1/2026,Commas,15%', 'Blue,Morgan Ray,,11/5/2026,Commas,65%',
    'Blue,Rowan Poe,102,11/5/2026,Commas,25%', 'Blue,Avery Roe,102,11/5/2026,Fragments,35%'].join('\n');
  const people = learnersInClass(parseReportExport('quill', csv), 'Blue');
  assert.ok(people.length > 0 && people.every(p => p.ambiguous));
  for (const person of people) assert.equal(practiceForLearner(person, true, 80).recommended, null);
});

test('Quill name-only repeats can be reviewed after confirming the provider export was filtered to one student', () => {
  const head = 'Class,Student,Date,Activity,Score';
  const body = ['Blue,Casey Rae,11/1/2026,Commas,90%', 'Blue,Casey Rae,11/2/2026,Sentence fragments,45%'];
  const report = parseReportExport('quill', [head, ...body].join('\n'));
  const person = learnersInClass(report, 'Blue')[0];
  assert.equal(person.ambiguous, true);
  assert.equal(person.canConfirmSingleLearner, true);
  assert.equal(practiceForLearner(person, true, 80).recommended, null);
  assert.equal(practiceForLearner(person, true, 80, true).recommended.item, 'Sentence fragments');
  const multi = parseReportExport('quill', [head, ...body, 'Blue,Avery Roe,11/2/2026,Commas,90%'].join('\n'));
  const unresolved = learnersInClass(multi, 'Blue').find(p => p.label === 'Casey Rae');
  assert.equal(unresolved.canConfirmSingleLearner, false);
  assert.equal(practiceForLearner(unresolved, true, 80, true).recommended, null);
});

test('only the reviewed instructional goal, roster ID and teacher-entered provider reference leave the local review', () => {
  const input = {provider:'ixl', student_id:studentId, skill:'Comparing fractions', practice_ref:' eqy ',
    evidence_kind:'export', student:'Private Student', score:48, file:'Private-name.csv', date:'2026-11-18'};
  assert.deepEqual(reviewedPractice(input), {provider:'ixl', student_id:studentId, skill:'Comparing fractions',
    practice_ref:'EQY', evidence_kind:'export'});
  for (const change of [{practice_ref:'A.2'}, {skill:'learner@example.org'}, {evidence_kind:'usage'},
    {student_id:'ProviderLearner123'}, {provider:'quill',practice_ref:'learner@example.org'},
    {provider:'quill',practice_ref:'https://example.org'}, {provider:'quill',practice_ref:'example.org/roster'},
    {provider:'quill',practice_ref:'Title for Student #1296'}, {provider:'quill',practice_ref:'Practice '.repeat(16)},
    {skill:'Call 415-555-5555'}, {skill:'Student-ID: A104'}]) {
    assert.equal(reviewedPractice({...input,...change}), null);
  }
  assert.equal(reviewedPractice({...input,provider:'quill',practice_ref:'Sentence Fragments – Practice',
    evidence_kind:'diagnostic'}).practice_ref, 'Sentence Fragments – Practice');
  const custom = {...input,skill:'Solving quadratic equations by factoring'};
  assert.equal(reviewedPractice(custom).skill,custom.skill);
  assert.equal(reviewedPractice({...custom,skill:'Private Student Practice'},['Private Student']),null);
  assert.equal(reviewedPractice({...custom,skill:'Goal '.repeat(26)}),null);
});
