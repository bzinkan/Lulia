import assert from 'node:assert/strict';
import test from 'node:test';
import { readerTurn, matchingLesson, pageSelection, readerPlan, sourceSummary } from '../src/lib/readerReview.mjs';
import { readerActions } from '../src/lib/readerActions.mjs';

const sample = { kind: 'article', title: 'Habitats', attribution: 'Earth', blocks: [{id:1, text:'A wetland.'}] };
test('every instructional choice reaches its correct operation without reusing a prior thread', () => {
  let count=0;
  for (const kind of ['article','selection','pdf','lesson']) {
    for (const [action] of readerActions[kind]) {
      const source={...sample,kind,action};
      if (action === 'lesson_plan') {
        assert.deepEqual(readerPlan('group','Habitats','Explain wetlands','2026-12-16',45), {
          class_id:'group',title:'Habitats',objective:'Explain wetlands',day:'2026-12-16',minutes:45,
        });
        assert.equal(readerTurn(source, 'group', {}),null);
      } else {
        const turn=readerTurn(source,'group',{focus:'Explain',count:5,level:'all'});
        assert.equal(turn.action,'from_reader');
        assert.equal(turn.reader_source.action,action);
        assert.equal(turn.class_id,'group');
        assert.equal(turn.reader_source.level,action==='differentiate'?'all':undefined);
        assert.equal('thread_id' in turn,false);
      }
      count++;
    }
  }
  assert.equal(count,16);
  assert.equal(readerTurn({...sample,action:'fill_grades'},'group',{}),null);
});

test('page selection never sends unchecked text or silently truncated pages', () => {
  assert.deepEqual(pageSelection([{id:2,text:'No',skip:true},{id:5,text:'Yes',unreadable:false}]),[{id:5,text:'Yes'}]);
  for (const block of [{id:5,text:'X',truncated:true},{id:6,text:'',unreadable:true},{id:9,text:'x'.repeat(20001)}])
    assert.equal(pageSelection([block]),null);
});
test('resolve the exact program and lesson in the selected class only', () => {
  const ref='SCI/'+'A'.repeat(32);
  const lesson={key:'1.4',title:'Weather',hmh_url:'https://www.hmhco.com/ui/#/allResources/SCI/pCID/'+'A'.repeat(32)};
  const shelf={units:[{lessons:[lesson]}]};
  assert.equal(matchingLesson(shelf,ref)?.key,'1.4');
  assert.equal(matchingLesson(shelf,ref.toLowerCase()),null);
  assert.equal(matchingLesson({units:[]},ref),null);
  assert.deepEqual(readerTurn({...sample,kind:'lesson',action:'exit_ticket',ref},'c',{lesson}),{
    action:'from_lesson',class_id:'c',lesson_key:'A'.repeat(32),template_id:'exit_ticket',
  });
});

test('manual textbook details can stand alone without claiming a textbook passage', () => {
  const source = {kind:'lesson', action:'worksheet', title:'Wetlands', attribution:'', blocks:[]};
  assert.deepEqual(readerTurn(source, 'group', {focus:'Water'}).reader_source, {...source,focus:'Water'});
  assert.equal(readerTurn({...source, blocks:[{id:1,text:'A reading.'}]}, 'group', {}).reader_source.blocks[0].text, 'A reading.');
  assert.equal(readerTurn({...source,action:'lesson_plan'},'group',{}), null);
});

test('text checked in Reader shows as one line that follows what is still checked', () => {
  const rows = [{id:1,text:'One.'},{id:2,text:'Two.'},{id:3,text:'Three.'}];
  assert.equal(sourceSummary(rows,'article','en.wikipedia.org'),'3 paragraphs from en.wikipedia.org');
  assert.equal(sourceSummary([{...rows[0],skip:true},...rows.slice(1)],'article','en.wikipedia.org'),'2 of 3 paragraphs from en.wikipedia.org');
  assert.equal(sourceSummary(rows.map(row=>({...row,skip:true})),'article','en.wikipedia.org'),'No paragraph is checked');
  assert.equal(sourceSummary(rows.slice(0,1),'selection',''),'1 passage');
});
