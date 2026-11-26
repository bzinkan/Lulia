import {test} from 'node:test';
import assert from 'node:assert/strict';
import {laterWindow, compareGoal, classGoalScores} from '../src/components/report-share/growthFollowup.mjs';

const old = {date_from:'2026-09-01',date_to:'2026-09-30'};
const week = {date_from:'2026-10-01',date_to:'2026-10-07'};
test('only a later separate period or later snapshot with the same start is comparable', () => {
  for (const next of [old, {...week,date_from:'2026-09-15'}, {...week,date_to:''}]) {
    assert.equal(laterWindow(old,next),false);
  }
  assert.ok(laterWindow(old,week));
  assert.ok(laterWindow(old,{...week,date_from:old.date_from}));
});
test('next practice reflects the saved target, direction, missing evidence, and score units', () => {
  assert.match(compareGoal(52.5,72,80,'quill'), /19.5 percentage points.*practice/i);
  assert.match(compareGoal(60,60,85,'ixl'), /unchanged.*worked example/i);
  assert.match(compareGoal(60,0,85,'ixl'), /down 60 SmartScore points.*worked example/i);
  assert.match(compareGoal(60,85,85,'ixl'), /met.*independent/i);
  assert.match(compareGoal(60,null,85,'ixl'), /same item/i);
});
test('class follow-ups use the reviewed learner and earlier skill, even after the starting skill changes', () => {
  const baseline = {...old,students:['a','b','c','gone'].map(student_id => ({student_id,status:'reviewed',skill:'Division'}))};
  const row = (student_id,ixlItems) => ({student_id,status:'reviewed',ixlItems});
  const skill = (score,date) => ({skill:'Division',score,date});
  const results = classGoalScores(baseline,[
    row('a',[{skill:'Addition',score:5},skill(0,'2026-10-02')]),
    row('b',[skill(95,'2026-09-24')]),row('c',[{skill:'Addition',score:83}]),row('new',[skill(70,'')]),
  ]);
  assert.deepEqual(results,{a:{skill:'Division',score:0}});
});
