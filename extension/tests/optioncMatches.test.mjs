import test from 'node:test';
import assert from 'node:assert/strict';
import {classPreference} from '../reader/optioncMatches.mjs';

const now = Date.UTC(2026, 11, 17);
const sender = {id:'reader',frameId:0,tab:{id:1},documentId:'doc',origin:'https://school.optionc.com',
  url:'https://school.optionc.com/assignment-grades?private'};
const pair = {classId:'ac31f628-57ee-41ad-9562-f2bb2171a452',label:'Science B',term:'Trimester 2',year:'2026',
  section:'Section 22',account:'Account 34',school:'School 1',end:'2027-02-01'};

function fixture() {
  const data = {'score-table-layout:example':true};
  const local = {get:async key => key ? {[key]:data[key]} : {...data}, set:async obj => Object.assign(data,obj),
    remove:async keys => {for (const key of [keys].flat()) delete data[key];}};
  const session = {get:async () => ({'optionc-fill:1': {origin:sender.origin,documentId:'doc',expires:now+500000}})};
  const query = (op, delta = {}, who = sender, time = now) =>
    classPreference({local,session}, {op,pair:op==='clear'?undefined:{...pair,...delta}},who,time);
  return {query,data,local,session};
}

test('Local preference survives a fresh worker, remains scoped, and stores only comparison digests', async () => {
  const {data,query,local,session} = fixture();
  assert.equal(await query('lookup'),'none');
  assert.equal(await query('remember'),'matched');
  assert.equal(await classPreference({local,session},{op:'lookup',pair},sender,now+1),'matched');
  for (const delta of [{school:'Other'},{term:'Trimester 1'},{account:'Account 35'},{year:'2027'},
    {classId:'ab31f628-57ee-41ad-9562-f2bb2171a453'}]) assert.equal(await query('lookup',delta),'none');
  for (const delta of [{label:'Science C'},{section:'another'},{section:''}]) assert.equal(await query('lookup',delta),'different');
  for (const value of [pair.classId,pair.school,pair.label,pair.term,pair.account,pair.section,sender.origin,'private'])
    assert.ok(!JSON.stringify(data).includes(value));
  assert.equal(await query('forget'),'none');
  assert.equal(await query('lookup'),'none');
});

test('Incomplete context can suggest but never auto-confirm, expired entries disappear, and Clear is scoped', async () => {
  const {query,data} = fixture();
  for (const delta of [{school:''},{term:''},{classId:'class-a'},{end:'2025-01-01'}])
    assert.equal(await query('remember',delta),'unavailable');
  assert.equal(await query('remember',{account:''}),'suggestion');
  assert.equal(await query('lookup',{account:''}),'suggestion');
  assert.equal(await query('remember',{end:'2026-12-17'}),'unavailable');
  await query('remember');
  const key = Object.keys(data).find(k => data[k].expires && data[k].strong);
  assert.equal(data[key].expires, Date.parse('2027-02-01'));
  data[key].expires = now;
  assert.equal(await query('lookup'),'none');
  assert.equal(data[key],undefined);
  await query('clear');
  assert.deepEqual(data,{'score-table-layout:example':true});
});

test('Only a live top-frame grant can read or clear links', async () => {
  const {query} = fixture();
  await query('remember');
  for (const delta of [{frameId:1},{documentId:'wrong'},{tab:{id:2}},{origin:'https://evil.example'},
      {url:'https://school.optionc.com.example.org/assignment-grades'}])
    assert.equal(await query('clear',{}, {...sender,...delta}),'unavailable');
  assert.equal(await query('clear',{},sender,now+500000),'unavailable');
  assert.equal(await query('remember',{grades:'private'}),'unavailable');
  assert.equal(await query('lookup'),'matched');
});
