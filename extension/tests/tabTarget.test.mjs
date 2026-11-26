import test from 'node:test';
import assert from 'node:assert/strict';
import {assertWorkingTarget, updateTabMarker} from '../tabTarget.mjs';

function fixture() {
  const grade = {windowId:2, tabId:7, origin:'https://nextgensms.optionc.com', attachmentId:'one', pair:'grade-6'};
  const tab = {id:7, windowId:2, active:true, url:grade.origin + '/gradebook', groupId:-1};
  const state = {'browser.window.2':{pair:grade.pair, attached:{id:'one',tabId:7}}};
  const win = {focused:true};
  const api = {
    storage:{session:{get:async k=>({[k]:state[k]}),set:async v=>Object.assign(state,v),remove:async k=>delete state[k]}},
    windows:{get:async()=>win},
    tabs:{get:async()=>tab, group:async()=>{ tab.groupId=5; return 5; }, ungroup:async()=>{tab.groupId=-1;},
      query:async()=>[tab]},
    tabGroups:{update:async()=>{}, get:async()=>({title:'Lulia'})},
    permissions:{contains:async()=>true},
    action:{setBadgeText:async()=>{}},
  };
  return {grade,tab,win,state,api};
}

test('a grade preview can only write to its attached and focused class and origin', async()=>{
  const {grade,tab,win,api}=fixture();
  await assertWorkingTarget(api,grade);
  for (const stale of [{...grade,pair:'other class'},{...grade,attachmentId:'old'},{...grade,origin:'https://other.school'}])
    await assert.rejects(assertWorkingTarget(api,stale));
  tab.active=false;
  await assert.rejects(assertWorkingTarget(api,grade));
  tab.active=true; win.focused=false;
  await assert.rejects(assertWorkingTarget(api,grade));
  win.focused=true; tab.pendingUrl=grade.origin+'/other';
  await assert.rejects(assertWorkingTarget(api,grade));
});

test('tab marking preserves pinned tabs, existing groups, and a teacher-edited Lulia group', async()=>{
  const {api,tab}=fixture();
  tab.pinned=true;
  await updateTabMarker(api,2,null,tab.id,true);
  assert.equal(tab.groupId,-1);
  tab.pinned=false; tab.groupId=10;
  await updateTabMarker(api,2,null,tab.id,true);
  assert.equal(tab.groupId,10);
  tab.groupId=-1;
  await updateTabMarker(api,2,null,tab.id,true);
  assert.equal(tab.groupId,5);
  api.tabGroups.get=async()=>({title:'Science prep'});
  await updateTabMarker(api,2,tab.id,null,false);
  assert.equal(tab.groupId,5);
});

test('declining grouping leaves the badge available and detaching cleans up a Lulia-owned group',async()=>{
  const {api,tab}=fixture();
  const badges=[];
  api.action.setBadgeText=async marker=>badges.push(marker);
  api.permissions.contains=async()=>false;
  await updateTabMarker(api,2,null,tab.id,true);
  assert.equal(tab.groupId,-1);
  assert.equal(badges[0].text,'ON');
  api.permissions.contains=async()=>true;
  await updateTabMarker(api,2,null,tab.id,true);
  await updateTabMarker(api,2,tab.id,null,false);
  assert.equal(badges.at(-1).text,'');
  assert.equal(tab.groupId,-1);
});
