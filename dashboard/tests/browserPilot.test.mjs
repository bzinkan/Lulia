import test from 'node:test';
import assert from 'node:assert/strict';
import { pilotOutcomes } from '../src/lib/browserPilot.mjs';
import { summarizeTasks, taskCSV } from '../src/lib/browserPilotReport.mjs';
import { createBrowserTask } from '../src/lib/browserTask.mjs';

test('a missing outcome receipt can be retried without preventing newer tasks from reporting', async () => {
  const data = new Map([['queue',JSON.stringify({old:'failed',newer:'completed'})]]);
  const storage = {getItem:k => data.get(k),setItem:(k,v) => data.set(k,v),removeItem:k => data.delete(k)};
  const seen = [];
  let offline = true;
  const outcomes = pilotOutcomes(storage,'queue',async (id,status) => {
    seen.push([id,status]);
    if (id === 'old' && offline) throw Error('offline');
  });
  await outcomes.flush();
  assert.deepEqual(seen,[['old','failed'],['newer','completed']]);
  assert.deepEqual(JSON.parse(data.get('queue')),{old:'failed'});
  offline = false;
  await outcomes.flush();
  assert.equal(data.size,0);
});

test('one command keeps its ID across plan and material, and reset does not undo completion', async () => {
  const requests = [], outcomes = [];
  const task = createBrowserTask({classId:'science', onOutcome:(...args) => outcomes.push(args),
    api:async (path,body,id) => {
      requests.push(id);
      if (path.endsWith('/plan')) return {steps:['make_material'],topic:'Rain',format:'worksheet',reply:'Preparing it.'};
      return {assignment_id:'practice',thread_id:'thread',message:'Ready in Create.'};
    }});
  await task.command('Make a worksheet on rain.');
  const first = task.state().taskId;
  task.reset();
  assert.deepEqual(requests,[first,first]);
  assert.deepEqual(outcomes,[[first,'completed']]);
});

test('pilot summaries count distinct teachers, retain failed spend, and leave unmatched bills blank', () => {
  const done = {teacher_id:'a',outcome:'completed',calls:3,credits_used:1,projected_credits:1,
    metered_usd:'0.21',actual_usd:'0.18'};
  const failed = {...done,teacher_id:'b',outcome:'failed',calls:1,credits_used:0,projected_credits:0,
    metered_usd:'0.04',actual_usd:null};
  assert.deepEqual(summarizeTasks([done,failed]),{teachers:2,completed:1,calls:4,credits:1,projectedCredits:1,
    metered:0.25,actual:0.18,reconciled:1});
  const partial = summarizeTasks([done,{...failed,outcome:'completed',metered_usd:null}]);
  assert.equal(partial.actual,null);
  assert.equal(partial.metered,null);
  assert.equal(partial.reconciled,1);
  assert.match(taskCSV([{kind:'site',actual_usd:null}]),/"site",""$/);
});
