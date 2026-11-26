import test from 'node:test';
import assert from 'node:assert/strict';
import { parseReportExport, summarizeReportExport, rankReportNeeds, approvedBrowserFact } from '../src/components/report-share/reportImport.mjs';

const range = { dateFrom: '2026-11-01', dateTo: '2026-11-30', target: 80 };

test('IXL Score Grid retains punctuation, blanks, zero scores, and excludes both duplicate names and summaries', () => {
  const parsed = parseReportExport('ixl', '\uFEFFSkill,"Bell, Alex",Jo Lee,Jo Lee,Eli Rae,Class average\r\n"E.4 Estimate quotients: 2-digit divisors",0,93,87,,60');
  assert.deepEqual(parsed.skills, ['E.4 Estimate quotients: 2-digit divisors']);
  assert.equal(parsed.dated, false);
  const summary = summarizeReportExport(parsed, { ...range, classLabel: '', skill: parsed.skills[0] });
  assert.deepEqual(summary, { numerator: 1, denominator: 1, unscored: 1, ambiguous: 2, invalidDate: 0 });
});

test('gradebook orientation and teacher-exported Quill activity attempts', () => {
  const grid = parseReportExport('ixl', 'Student,E.1 Ratios,E.2 Add fractions\nJo Lee,79,90\nAlex Bell,81,15');
  assert.equal(summarizeReportExport(grid, { ...range, classLabel: '', skill: grid.skills[0] }).numerator, 1);
  const parsed = parseReportExport('quill', 'Class,Student Name,Student Email,Completed Date,Activity,Score,Standard,Tool\nBlue,A Bell,ab@example.com,11/1/2026,"Commas, continued",50%,L.5,Quill Grammar\nBlue,A Bell,ab@example.com,11/3/2026,"Commas, continued",90%,L.5,Quill Grammar\nBlue,B Ray,b@example.com,11/3/2026,"Commas, continued",Completed,L.5,Quill Lessons\nGreen,A Bell,ab@example.com,11/2/2026,"Commas, continued",10%,L.5,Quill Grammar\nBlue,C Ray,c@example.com,12/1/2026,"Commas, continued",15%,L.5,Quill Grammar\nBlue,D Ray,d@example.com,not dated,"Commas, continued",20%,L.5,Quill Grammar');
  assert.deepEqual(parsed.classes, ['Blue', 'Green']);
  assert.deepEqual(parsed.skills, ['Commas, continued']);
  assert.deepEqual(summarizeReportExport(parsed, { ...range, classLabel: 'Blue', skill: parsed.skills[0] }),
    { numerator: 0, denominator: 1, unscored: 1, ambiguous: 0, invalidDate: 1 });
  assert.throws(() => summarizeReportExport(parsed, { ...range, classLabel: '', skill: parsed.skills[0] }));
});

test('Score Grid removes summary rows before counting or ranking instructional skills', () => {
  const csv = [
    'Skill,Alex Bell,Jo Lee,Em Ray,Eli Rae,Ian Faro',
    'B.2 Compare fractions,91,83,90,70,90',
    'Class average,45,65,65,66,62',
    'Overall median SmartScore,56,70,70,70,70',
  ].join('\n');
  const parsed = parseReportExport('ixl', csv);
  assert.deepEqual(parsed.skills, ['B.2 Compare fractions']);
  const ranked = rankReportNeeds(parsed, { ...range, classLabel:'' });
  assert.deepEqual(ranked.map(({skill,numerator,denominator}) => [skill,numerator,denominator]),
    [['B.2 Compare fractions',1,5]]);
});

test('class fact contains only canonical instructional terms, real dates, numbers and fixed source labels', () => {
  const raw = { ...range, source: 'ixl', method: 'csv', skill: 'Fraction operations', numerator: 3, denominator: 5, student: 'Private Name', classLabel: 'Private Class' };
  assert.deepEqual(approvedBrowserFact(raw), { ...range, source: 'ixl', method: 'csv', skill: 'Fraction operations', numerator: 3, denominator: 5 });
  for (const input of [{ ...raw, skill: 'Private Name' }, { ...raw, numerator: 6 }, { ...raw, dateFrom: '2026-02-30' },
    { ...raw, method: 'unknown' }, { ...raw, dateTo: '2026-10-31' }]) assert.equal(approvedBrowserFact(input), null);
});

test('refuses unrelated, ragged or malformed files and handles multi-line quoted fields', () => {
  assert.throws(() => parseReportExport('ixl', 'Foo,Bar\na,b'));
  assert.throws(() => parseReportExport('quill', 'Student,Activity,Date,Score\n"A,B,x,1'));
  assert.throws(() => parseReportExport('quill', 'Student,Activity,Date,Score\nA,B,x,1,5'));
  const parsed = parseReportExport('quill', 'Student,Activity,Date,Score\r\n"A ""B""","Cats,\r\ndogs",3/7/18,75%');
  assert.equal(parsed.records[0].date, '2018-03-07');
  assert.equal(parsed.skills[0], 'Cats, dogs');
});

test('an IXL report with a blank corner is recognized from skill codes and ranks only supported class needs', () => {
  const parsed = parseReportExport('ixl', 'Score Grid\n,Alex Bell,Jo Lee,Em Ray,Eli Rae,Ian Faro,Class average\nA.1 Place value,87,90,90,71,90,85\nB.2 Compare fractions,12,61,65,60,82,50\nC.9 Multiply fractions,20,,,,,20');
  const ranked = rankReportNeeds(parsed, { ...range, classLabel: '' });
  assert.deepEqual(ranked.map(row => [row.skill, row.numerator, row.denominator]), [['B.2 Compare fractions', 4, 5], ['A.1 Place value', 1, 5]]);
  assert.equal(ranked[0].instructionalSkill, 'Comparing fractions');
});

test('counts conflicting identities, missing IDs that overlap a known learner, and conflicting same-day scores as ambiguous', () => {
  const parsed = parseReportExport('quill', 'Student,Student ID,Activity,Date,Score\nA Bell,101,Commas,11/1/26,75%\nB Bell,101,Commas,11/2/26,82%\nC Bell,102,Commas,11/1/26,83%\nC Bell,,Commas,11/1/26,70%\nD Bell,103,Commas,11/1/26,95%\nD Bell,103,Commas,11/1/26,75%\nE Bell,104,Commas,11/1/26,54%');
  assert.deepEqual(summarizeReportExport(parsed, { ...range, classLabel: '', skill: 'Commas' }),
    { numerator: 1, denominator: 1, unscored: 0, ambiguous: 6, invalidDate: 0 });
});

test('gradebook reports omitted columns and separates teaching contexts across grades', () => {
  const parsed = parseReportExport('ixl', 'Class,Grade,Student,A.1 Ratio tables,Unlabeled activity\nBlue,5,A,65,90\nBlue,6,B,75,25');
  assert.equal(parsed.omittedColumns, 1);
  assert.equal(parsed.skills.length, 2);
  assert.ok(parsed.skills.some(label => label.includes('Grade 5')));
});
