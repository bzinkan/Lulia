import assert from 'node:assert/strict';
import test from 'node:test';
import { cleanReaderSource, readerSourceToken, claimReaderSource } from '../src/lib/readerSourceTransfer.mjs';

const id='101189bd-b457-46f0-9f15-019bbbc56790';
const sample={kind:'article',action:'comprehension',title:'Rain',attribution:'Science',blocks:[{id:3,text:'Clouds are visible.'}]};

test('only approved text and numbered evidence reach Create', () => {
  assert.deepEqual(cleanReaderSource(sample),sample);
  for (const edit of [{kind:'gradebook'},{action:'import_scores'},{url:'https://example.org'},
    {title:'user@example.org'}, {blocks:[...sample.blocks,...sample.blocks]},
    {blocks:[{id:1,text:'x'.repeat(20001)}]}, {blocks:[{id:1,text:'x',name:'Sam'}]},
    {kind:'pdf', action:'worksheet'}, {kind:'lesson',action:'lesson_plan',ref:'wrong'}]) {
    assert.equal(cleanReaderSource({...sample,...edit}),null);
  }
  assert.ok(cleanReaderSource({kind:'pdf',action:'quiz_test',title:'Choose a PDF',attribution:'',blocks:[]}));
});

test('one opaque nonce, malformed or unavailable claims fail closed', async () => {
  const hash='#reader-source='+id;
  assert.equal(readerSourceToken(hash), id);
  assert.equal(readerSourceToken(hash+'&url=private'),null);
  const runtime={sendMessage:(_,message,done)=>{assert.deepEqual(message,{id,type:'claim-reader-source'});done(sample)}};
  assert.deepEqual(await claimReaderSource(runtime,hash), sample);
  assert.equal(await claimReaderSource(null,hash), null);
  assert.equal(await claimReaderSource({...runtime,lastError:{}},hash),null);
});
