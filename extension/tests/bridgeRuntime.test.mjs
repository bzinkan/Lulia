import assert from 'node:assert/strict';
import test from 'node:test';
import { installBrowserBridge } from '../bridgeRuntime.mjs';
import { PORT_NAME, destinationKey } from '../bridge.mjs';

function event() {
  const listeners = [];
  return {addListener(fn) { listeners.push(fn); }, emit(...args) { for (const fn of listeners) fn(...args); }};
}

function store() {
  const rows = {};
  return {
    async get(key) { return {[key]:rows[key]}; },
    async set(values) { Object.assign(rows,values); },
    async remove(key) { delete rows[key]; },
  };
}

function fixture() {
  const origin = 'https://lulialessonlab.com';
  const panelUrl = 'chrome-extension://dev/sidepanel.html';
  const api = {
    runtime:{id:'dev',getURL:() => panelUrl, getManifest:() => ({externally_connectable:{matches:[origin+'/*']}}),
      onConnectExternal:event(),onMessage:event()},
    storage:{local:store(),session:store()}, action:{onClicked:event()},
    tabs:{onRemoved:event(),onUpdated:event()}, windows:{onRemoved:event()},
    sidePanel:{open:async () => {}},
  };
  installBrowserBridge(api);
  function connect(teacherId,classId,tabId,windowId) {
    const sent = [];
    const port = {name:PORT_NAME, sender:{origin,frameId:0,url:origin+'/dashboard',tab:{id:tabId,windowId}},
      onMessage:event(),onDisconnect:event(),postMessage:m => sent.push(m),disconnect() {this.onDisconnect.emit();}};
    api.runtime.onConnectExternal.emit(port);
    port.onMessage.emit({type:'register',teacherId,classId,className:classId});
    return {sent,port,key:destinationKey({origin,teacherId,classId,tabId})};
  }
  function panel(windowId,type,params = {}) {
    return new Promise(resolve => api.runtime.onMessage.emit({windowId,type,...params},{id:'dev',url:panelUrl},resolve));
  }
  return {connect,panel,api};
}

test('only the explicitly paired window and class can send to a teacher conversation', async () => {
  const {connect,panel} = fixture();
  const first = connect('teacher-a','room-1',11,1);
  const second = connect('teacher-a','room-2',12,1);
  const other = connect('teacher-b','room-1',20,2);
  const view = await panel(1,'state');
  assert.deepEqual(view.choices.map(c => c.key),[first.key,second.key]);
  assert.equal((await panel(1,'pair',{key:other.key})).ok,false);
  await panel(1,'pair',{key:second.key});
  const current = {pair:second.key, taskId:'', attachmentId:''};
  assert.equal((await panel(1,'command',{...current,text:'Make a review activity'})).ok,true);
  assert.equal(second.sent.filter(m => m.type === 'command').length,1);
  for (const client of [first,other]) assert.equal(client.sent.filter(m => m.type === 'command').length,0);
  assert.equal((await panel(2,'command',{...current,text:'Wrong window'})).ok,false);
  second.port.onMessage.emit({type:'snapshot',snapshot:{taskId:'new-task',status:'Editing'}});
  assert.equal((await panel(1,'stop',current)).ok,false);
  const replacement = connect('other-teacher','room-3',12,1);
  const afterLogin = await panel(1,'state');
  assert.equal(afterLogin.pair,'');
  assert.ok(!afterLogin.choices.some(c => c.key === second.key));
  assert.equal((await panel(1,'command',{...current,taskId:'new-task',text:'Stale identity'})).ok,false);
  await panel(1,'pair',{key:replacement.key});
  replacement.port.disconnect();
  assert.equal((await panel(1,'state')).pair,'');
});

test('official provider steps stay in the selected class and exact vendor tab without site access', async () => {
  const {connect,panel,api} = fixture();
  const client = connect('teacher-a','room-1',11,1);
  const other = connect('teacher-a','room-2',12,1);
  const tab = {id:31,windowId:1,url:'https://www.ixl.com/math'};
  api.tabs.get = async () => tab;
  api.tabs.update = async (id,{active}) => (id === tab.id && active ? tab : null);
  api.action.onClicked.emit(tab);
  await panel(1,'pair',{key:client.key});
  const show = (port,provider,practiceRef,evidenceKind='export') => port.onMessage.emit({type:'showProviderSteps',id:'1',provider,practiceRef,evidenceKind});
  show(other.port,'ixl','Fraction models');
  assert.equal((await panel(1,'state')).providerSteps,undefined);
  assert.equal(other.sent.at(-1).ok,false);
  show(client.port,'ixl','ABC');
  assert.deepEqual((await panel(1,'state')).providerSteps,{provider:'ixl',practiceRef:'ABC',evidenceKind:'export'});
  show(client.port,'ixl','Order fractions');
  assert.equal((await panel(1,'state')).providerSteps.practiceRef,'Order fractions');
  const state = await panel(1,'state');
  await panel(1,'command',{pair:client.key,taskId:'',attachmentId:state.attachment.id,text:'What about this student here?'});
  assert.equal(client.sent.at(-1).attachedProvider,'ixl');
  show(client.port,'quill','Comma placement','diagnostic');
  assert.equal((await panel(1,'state')).providerSteps,undefined);
  assert.equal(client.sent.at(-1).ok,false);
  tab.url = 'https://www.quill.org/teachers/classrooms/dashboard';
  api.action.onClicked.emit(tab);
  show(client.port,'quill','Comma placement','diagnostic');
  assert.equal((await panel(1,'state')).providerSteps.practiceRef,'Comma placement');
  client.port.onMessage.emit({type:'clearProviderSteps'});
  assert.equal((await panel(1,'state')).providerSteps,undefined);
  show(client.port,'quill','Student ID: 98345');
  assert.equal((await panel(1,'state')).providerSteps,undefined);
  show(client.port,'quill','Comma placement');
  tab.url = 'https://elsewhere.test';
  api.tabs.onUpdated.emit(tab.id,{status:'complete'},tab);
  assert.equal((await panel(1,'state')).providerSteps,undefined);
  show(client.port,'quill','Comma placement');
  assert.equal((await panel(1,'state')).providerSteps,undefined);
  assert.equal(client.sent.at(-1).ok,false);
  assert.ok(!client.sent.some(m => m.type === 'sitePractice'));
});
