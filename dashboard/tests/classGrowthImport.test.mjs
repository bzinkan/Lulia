import test from 'node:test';
import assert from 'node:assert/strict';
import { parseIxl, parseMap, buildClassGrowthReview, growthGoal } from '../src/components/report-share/classGrowthImport.mjs';

const roster = [
  {student_id:'a',display_name:'Ada Fox'},
  {student_id:'b',display_name:'Ben Kay'},
  {student_id:'c',display_name:'Cam Lee'},
];
const scope = {classLabel:'',grade:'5',subject:'Math',dateFrom:'2026-08-01',dateTo:'2026-11-28',target:80};
const grid = 'Skill,"Fox, Ada",Ben Kay,Cam Lee\nA.1 Fractions,48,100,\nB.2 Ratios,75,95,';
const mapCsv = [
  'StudentLastName,StudentFirstName,StudentID,Grade,Subject,Course,TestName,TestRITScore,TermName,TestStartDate,GrowthMeasureYN,Goal1RitScore',
  'Fox,Ada,10001,5,Mathematics,Math 2-5,Growth Math,211,Fall 2026,2026-09-05,TRUE,200',
  'Fox,Ada,10001,5,Mathematics,Math 2-5,Growth Math,235,Fall 2026,2026-09-08,FALSE,200',
  'Kay,Ben,10002,5,Mathematics,Math 2-5,Growth Math,221,Fall 2026,2026-09-05,TRUE,200',
  'Fox,Ada,10001,5,Language Arts,Reading,Growth Reading,195,Fall 2026,2026-09-05,TRUE,180',
  'Fox,Ada,10001,5,Mathematics,Math 2-5,Growth Math,203,Spring 2026,2026-04-02,TRUE,198',
].join('\n');
const review = (args = {}) => buildClassGrowthReview({ixl:parseIxl(grid),roster,scope,...args});

test('a class review joins reviewed MATHEMATICS RITs and reports scored coverage; blank is unknown', () => {
  const map = parseMap(mapCsv);
  assert.equal(map.assessments.length,3);
  assert.equal(map.omitted,1);
  const assessment = map.assessments.find(a => a.subject === 'Mathematics' && a.term === 'Fall 2026');
  const result = review({map,scope:{...scope,mapAssessment:assessment.key}});
  assert.deepEqual(result.students.map(s => [s.student_id,s.status,s.skill,s.score,s.rit]), [
    ['a','reviewed','A.1 Fractions',48,211],
    ['b','reviewed','B.2 Ratios',95,221],
    ['c','unscored',null,null,null],
  ]);
  assert.deepEqual(result.skills,[
    {skill:'A.1 Fractions',scored:2,below:1},
    {skill:'B.2 Ratios',scored:2,below:1},
  ]);
  assert.equal(result.students[0].map_date,'2026-09-05');
  assert.match(result.students[0].goal,/two independently.*SmartScore.*target of 80/);
  assert.equal(result.students[0].goal,growthGoal('A.1 Fractions',48,80));
  assert.match(result.students[1].goal,/explain their method/);
  const reading = map.assessments.find(a => a.test.includes('Reading'));
  assert.throws(() => review({map,scope:{...scope,mapAssessment:reading.key}}), /subject/i);
  assert.throws(() => review({map}), /assessment/i);
});

test('ambiguous source names and one-to-one match edits cannot silently attribute scores', () => {
  const ixl = parseIxl('Student,Student ID,Skill,SmartScore\nAlex Rae,i1,A.1 Fractions,45\nAlex Rae,i2,A.1 Fractions,85');
  const input = review({ixl});
  assert.equal(input.students.filter(s => s.score !== null).length,0);
  const [one,two] = input.matches;
  assert.deepEqual([one.sourceId,two.sourceId],['i1','i2']);
  const overlap = review({ixl,overrides:{[one.key]:'a',[two.key]:'a'}});
  assert.ok(overlap.conflicts > 0);
  assert.equal(overlap.students[0].status,'unmatched');
  const resolved = review({ixl,overrides:{[one.key]:'a',[two.key]:'b'}});
  assert.equal(resolved.conflicts,0);
  assert.deepEqual(resolved.students.map(s => s.score),[45,85,null]);
  const duplicateColumns = review({ixl:parseIxl('Skill,Ada Fox,Ada Fox\nA.1 Fractions,75,94')});
  assert.equal(duplicateColumns.matches[0].blocked,true);
  assert.equal(duplicateColumns.students[0].status,'unmatched');
});

test('long IXL layout scopes classes, subjects, grades and dates; latest-day conflicts excluded', () => {
  const ixl = parseIxl([
    'Class,Grade,Subject,Student,Student ID,Skill,SmartScore,Last practiced',
    'Blue,5,Math,Ada Fox,one,A.1 Fractions,12,9/2/2026',
    'Blue,5,Math,Ada Fox,one,A.1 Fractions,47,9/12/2026',
    'Blue,5,Math,Ada Fox,one,B.2 Ratios,65,9/12/2026',
    'Blue,5,Math,Ada Fox,one,B.2 Ratios,85,9/12/2026',
    'Blue,5,Math,Ada Fox,one,A.1 Fractions,98,06/01/2026',
    'Blue,6,Math,Ada Fox,one,A.1 Fractions,1,09/15/2026',
    'Blue,5,Science,Ada Fox,one,A.1 Fractions,1,09/15/2026',
    'Green,5,Math,Ada Fox,one,A.1 Fractions,1,09/15/2026',
  ].join('\n'));
  const result = review({ixl,scope:{...scope,classLabel:'Blue'}});
  assert.deepEqual(result.students[0].ixlItems,[{skill:'A.1 Fractions',score:47,date:'2026-09-12'}]);
  assert.equal(result.omittedScores,1);
});

test('MAP never consumes goal RITs, percentiles, unnamed subjects or conflicting test rows as overall scores', () => {
  for (const header of ['Student,Subject,Goal1RitScore','Student,Subject,Percentile','Student,RIT Score']) {
    assert.throws(() => parseMap(header+'\nAda Fox,Math,200'));
  }
  const map = parseMap('Student,StudentID,Subject,TestRITScore,Term\nAda Fox,1,Math,201,Fall 2026\nAda Fox,1,Math,205,Fall 2026');
  const result = review({map,scope:{...scope,mapAssessment:map.assessments[0].key}});
  assert.equal(result.students[0].rit,null);
  assert.ok(result.omittedScores > 0);
  assert.equal(review().students[0].score,result.students[0].score);
});

test('report preambles, duplicate case variants and a gradebook orientation use the declared scope', () => {
  const ixl = parseIxl('Subject: Math\nGrade,5\nClass: Blue\nStudent,A.1 Fractions,a.1 fractions\nAda Fox,60,75\nBen Kay,0,0');
  assert.deepEqual(ixl.classes,['Blue']);
  assert.deepEqual(ixl.grades,['5']);
  assert.deepEqual(ixl.subjects,['Math']);
  const tabularFilters = parseIxl('Subject,Grade,Class\nMath,5,Blue\n' + grid);
  assert.deepEqual(tabularFilters.subjects,['Math']);
  assert.deepEqual(tabularFilters.grades,['5']);
  assert.deepEqual(tabularFilters.classes,['Blue']);
  assert.throws(() => review({ixl,scope:{...scope,classLabel:'Blue',grade:'6'}}),/grade/);
  const result = review({ixl,scope:{...scope,classLabel:'Blue'}});
  assert.equal(result.students[0].status,'unscored');
  assert.equal(result.students[1].score,0);
  assert.deepEqual(result.skills,[{skill:'A.1 Fractions',scored:1,below:1}]);
});

test('skipped and indistinguishable records cannot link by override; only public skill labels reach report rows', () => {
  const ixl = parseIxl('Skill,Ada Fox,"Fox, Ada",Ben Kay,Clark Vale\nA.1 Read fractions,45,75,85,\nB.1 Private Clark Vale results,25,21,15,');
  const first = review({ixl});
  const keys = first.matches.filter(m => m.blocked).map(m => m.key);
  assert.equal(keys.length,2);
  const result = review({ixl,overrides:{[keys[0]]:'c',[keys[1]]:'skip'}});
  assert.ok(!result.students.some(s => s.skill?.includes('Private')));
  assert.equal(result.students[2].status,'unmatched');
  assert.equal(result.students[0].status,'unmatched');
  assert.equal(result.students[1].skill,'A.1 Read fractions');
});

test('separate official courses, conflict in subject and individual testing dates remain distinguishable', () => {
  const map = parseMap('StudentName,StudentID,Subject,Course,TestName,TestDate,RIT Score\nAda Fox,1,Mathematics,Math 5,Math Growth,11/10/2026,210\nAda Fox,1,Mathematics,Math 6,Math Growth,11/10/2026,215\nAda Fox,1,Mathematics,Math 5,Math Growth,9/12/2026,206\nAda Fox,1,Science,Reading,Reading,11/10/2026,195');
  assert.equal(map.omitted,1);
  assert.equal(map.assessments.length,3);
  const assessment = map.assessments.find(a => a.test.includes('Math 5') && a.term === '2026-11-10');
  assert.equal(review({map,scope:{...scope,mapAssessment:assessment.key}}).students[0].rit,210);
});

test('district MAP records for different school classes and grades stay separate through review', () => {
  const map = parseMap([
    'StudentName,StudentID,Subject,TermName,TestRITScore,SchoolName,ClassName,Grade',
    'Ada Fox,s01,Math,Fall 2026,205,Lincoln,Green,5',
    'Ada Fox,s02,Math,Fall 2026,221,Lake,Blue,5',
    'Ada Fox,s03,Math,Fall 2026,231,Lake,Blue,6',
  ].join('\n'));
  assert.equal(map.assessments.length,3);
  assert.throws(() => review({map}),/Choose one MAP assessment/);
  const chosen = map.assessments.find(a => a.cohort === 'Lake · Blue · Grade 5');
  const {students,skills} = review({map,scope:{...scope,mapAssessment:chosen.key}});
  assert.equal(students[0].rit,221);
  assert.doesNotMatch(JSON.stringify([students,skills]),/Lake|s02|Blue/);
});

test('nested headings do not leak another class’s names, source identifiers or control characters', () => {
  const ixl = parseIxl([
    'Class,Student,Student ID,Skill,SmartScore',
    'Green,"Vale, Clark",X720W,A.1 Fractions,55',
    'Blue,Ada Fox,student-a,A.2 Notes for Clark Vale,62',
    'Blue,Ada Fox,student-a,A.3 Notes for X720W,64',
    'Blue,Ada Fox,student-a,A.4 Notes for Vale Clark,65',
    'Blue,Ada Fox,student-a,A.5 Notes with \u202e directional mark,28',
    'Blue,Ada Fox,student-a,A.1 Fractions,75',
  ].join('\n'));
  const result = review({ixl,scope:{...scope,classLabel:'Blue'}});
  assert.deepEqual(result.skills,[{skill:'A.1 Fractions',scored:1,below:1}]);
  assert.equal(result.omittedScores,4);
  assert.equal(result.allowsInstruction('Complete a second example. Show your work.'),true);
  assert.equal(result.allowsInstruction('Ask Clark Vale to complete a second example.'),false);
  assert.equal(result.allowsInstruction('Report for X720W'),false);
});
