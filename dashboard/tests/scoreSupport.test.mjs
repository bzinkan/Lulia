import test from 'node:test';
import assert from 'node:assert/strict';
import { reviewScores, preparePractice, ixlReading, readerPreview } from '../src/lib/scoreSupport.mjs';
import { mapScoreTable, validScoreTable, takeScoreTable } from '../src/lib/scoreTableImport.mjs';

const reading = {
  people: ['Ada Finch', 'Ben Vale', 'Jo Smith', 'Kim King', 'Ron Rae', 'Mia Poe', 'Son Lee', 'Tes May'].map(
    (name, i) => ({ name, key: 'p' + i, student_id: i === 7 ? null : 's' + i })),
  conflicts: ['Jem Pond', 'Pond, Jem'],
  columns: [{ title: 'Private title', kind: 'fraction', out_of: 10,
    values: { p0: '0/10', p1: '6/10', p2: '7/10', p3: 'Excused', p4: '', p5: 'Unrecognized', p6: '12/10', p7: '1/10' } }],
};

test('support uses strictly below the cutoff, retains genuine zero and separates exceptions', () => {
  const result = reviewScores(reading, '70');
  assert.deepEqual(result.below.map(x => x.name), ['Ada Finch', 'Ben Vale']);
  assert.equal(result.below[0].evidence, '0/10');
  assert.equal(result.valid, 3);
  assert.deepEqual(result.exceptions.map(x => x.reason).sort(), ['Blank', 'Duplicate', 'Duplicate', 'Excused', 'Invalid', 'Invalid', 'Unmatched']);
  assert.equal(reviewScores(reading, 60).below.length, 1);
  assert.equal(reviewScores(reading, '').error.length > 0, true);
  assert.equal(reviewScores(reading, 103).error.length > 0, true);
  const percent = { ...reading, columns: [{ kind: 'percent', out_of: 100, values: { p0: '69.9%', p1: '70%' } }] };
  assert.equal(reviewScores(percent, 70).below.length, 1);
  const repeated = { ...reading, people: [...reading.people, { ...reading.people[1], key: 'p42' }] };
  assert.equal(reviewScores(repeated, 70).below.length, 1);
});

test('IXL stays in SmartScore units and repeated attempts are not mistaken for a single score', () => {
  const grid = { students: [{id: '1', name: 'Ada Finch'}, {id: '2', name: 'Jo Smith'}] };
  const skill = { name: 'Fractions', cells: [{id:'1', score:0},{id:'2',score:9},{id:'2',score:10}] };
  const view = ixlReading(grid, skill, { '1':'s0', '2':'s2' });
  assert.ok(reviewScores(view, '').error);
  assert.equal(reviewScores(view, 50).below[0].evidence, 'SmartScore 0');
  assert.equal(reviewScores(view, 50).exceptions[0].reason,'Duplicate');
});

test('the support action stays in the one-use transfer, restricted to its review tab and path', () => {
  const raw = { title: 'Test', partial: true, mode:'points', maximum:'10', rows:[['Ada Finch','0']] };
  const id = 'b9142d3d-78a6-43c1-a635-8189553d8dba';
  const sender = { origin: 'https://lulialessonlab.com', frameId: 0, tab:{id:13} };
  for (const action of ['import_scores','support','reteach']) {
    const report = mapScoreTable({ ...raw, action }).report;
    assert.equal(report.action,action);
    assert.equal(report.partial,true);
    assert.ok(validScoreTable(report));
    assert.equal(validScoreTable({ ...report, action: 'fill_grades' }),false);
    const reports = new Map([[id,{tabId:13,expires:500,report}]]);
    const url = sender.origin + '/grades/score-table';
    for (const suffix of ['?other=1','#other']) assert.equal(takeScoreTable(reports,id,{...sender,url:url+suffix},0),null);
    assert.equal(takeScoreTable(reports,id,{...sender,url:url+'#'+id},0),report);
  }
  assert.ok(mapScoreTable({...raw,action:'worksheet'}).error);
  assert.ok(validScoreTable(mapScoreTable(raw).report));
});

test('the private review can only read matches and reteach sends a fresh teacher-confirmed skill, never the report', async () => {
  const requests = [];
  const request = async (url, init) => {
    requests.push([url,init.method,init.body]);
    return { ok: true, json: async () => reading };
  };
  const preview = await readerPreview(request, 'class-1', new Blob(['fake']), 'Quiz', new AbortController().signal);
  assert.equal(reviewScores(preview, 70).valid,3);
  assert.deepEqual(requests[0].slice(0,2), ['/api/v1/gradebook/classes/class-1/score-file/read','POST']);
  assert.equal(requests[0][2].get('support_review'),'true');
  assert.equal(requests.length,1);
  for (const unsafe of ['', 'Ada Finch missed fractions', 'Ada needs help', 'staff@example.edu', '6/10 on quiz 2']) {
    assert.ok(preparePractice('class-1',unsafe,reading).error, unsafe);
  }
  const result = preparePractice('class-1','  Equivalent fractions  ',reading);
  assert.deepEqual(result.body,{ class_id:'class-1', action:'make', template_id:'worksheet', student_support:'tutorial', message:'Equivalent fractions' });
});

test('exact decimal boundaries and private score references are handled conservatively', () => {
  const fractional = { ...reading, columns: [{kind:'fraction', out_of:27, values:{p0:'18.9/27',p1:'18.8999/27'}}] };
  assert.deepEqual(reviewScores(fractional,70).below.map(p=>p.name),['Ben Vale']);
  for (const text of ['SmartScore 43','student #5 scored 6/10','6 out of 10 on fractions']) {
    assert.ok(preparePractice('c',text,reading).error,text);
  }
  assert.equal(preparePractice('c','compare 1/2 and 1/3',reading).body.message,'compare 1/2 and 1/3');
});
