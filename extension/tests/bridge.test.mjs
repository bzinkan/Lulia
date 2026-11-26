import assert from 'node:assert/strict';
import test from 'node:test';
import { attachmentFor, capabilityForPanel, destinationKey, safeResource, snapshotForPanel, teacherPage } from '../bridge.mjs';
import { searchResourcePage, reviewResourcePage } from '../resources.mjs';

test('the toolbar distinguishes official export sites, local fixtures and usable resources', () => {
  assert.equal(attachmentFor('https://ca.ixl.com/class/1').mode, 'export');
  assert.equal(attachmentFor('https://quill.org/teachers').mode, 'export');
  assert.equal(attachmentFor('https://www.ixl.com./analytics').mode, 'export');
  assert.equal(attachmentFor('https://quill.org./teachers').mode, 'export');
  assert.equal(attachmentFor('https://lulialessonlab.com./dashboard'),null);
  assert.equal(attachmentFor('https://school.test/course/view.php?id=5').mode, 'resource');
  assert.equal(attachmentFor('http://localhost:8123/ixl-score-grid.html', true).mode, 'fixture');
  assert.equal(attachmentFor('chrome://settings'), null);
  assert.equal(attachmentFor('https://school.test/grade/report/grader/index.php?id=4'),null);
  assert.equal(attachmentFor('https://lulialessonlab.com/dashboard'), null);
});

test('each destination binds the teacher, class, origin and browser tab', () => {
  const base = { origin: 'https://lulialessonlab.com', tabId: 14, teacherId: 't1', classId: 'c1' };
  for (const change of [{ origin: 'http://localhost:3001' }, { tabId: 19 }, { teacherId: 't2' }, { classId: 'c2' }]) {
    assert.notEqual(destinationKey(base), destinationKey({ ...base, ...change }));
  }
});

test('site guidance distinguishes vendor workflows and reports ordinary controls only once inspected', () => {
  const ordinary=attachmentFor('https://lessons.example/activities');
  assert.match(capabilityForPanel(ordinary),/Choose Work on this tab/);
  assert.match(capabilityForPanel(ordinary,null,true),/checks each new page/);
  assert.match(capabilityForPanel(ordinary,{read:false}),/limits Lulia’s access/);
  const readOnly=capabilityForPanel(ordinary,{read:true,write:false,browse:true,change:false});
  assert.match(readOnly,/follow teaching links.*You make changes directly/);
  assert.doesNotMatch(readOnly,/search this page|prepare a change/);
  assert.match(capabilityForPanel(ordinary,{read:true,write:true,search:true,change:true}),/search this page.*confirm submission/);
  assert.match(capabilityForPanel(attachmentFor('https://www.ixl.com/math')),/IXL export.*You suggest/);
  assert.match(capabilityForPanel(attachmentFor('https://www.quill.org/teachers')),/Quill diagnostic or export.*You choose/);
  assert.match(capabilityForPanel(attachmentFor('https://www.youtube.com/')),/class grade.*gradable worksheet/);
});

test('only top-level teacher app pages can connect', () => {
  const origin = 'https://lulialessonlab.com';
  const sender = {origin, tab:{id:4}, frameId:0, url:origin+'/dashboard?browser=1'};
  assert.ok(teacherPage(sender));
  for (const path of ['/', '/login', '/join/abc','/play/test','/auth/done']) {
    assert.equal(teacherPage({...sender,url:origin+path}),false);
  }
  assert.equal(teacherPage({...sender,frameId:1}),false);
  assert.equal(teacherPage({...sender,url:'https://elsewhere.test/dashboard'}),false);
});

test('only teacher-reviewed instructional text crosses the browser bridge', () => {
  const approved = {title:'Compare fractions', excerpt:'Use a number line.', host:'school.test', reviewed:true};
  assert.deepEqual(safeResource(approved, 'https://school.test'), {title:approved.title, excerpt:approved.excerpt, host:approved.host});
  assert.equal(safeResource({...approved, reviewed:false}, 'https://school.test'), null);
  assert.equal(safeResource({...approved, excerpt:'Learner student@example.edu'}, 'https://school.test'), null);
  assert.equal(safeResource({...approved, excerpt:'Student name: Avery Brooks'}, 'https://school.test'), null);
  assert.equal(safeResource({...approved, host:'other.test'}, 'https://school.test'), null);
  assert.deepEqual(snapshotForPanel({taskId:'93', messages:[{role:'assistant',text:'Draft ready',raw:{student:'Private'}}],status:'Ready', scores:[4]}), {taskId:'93',messages:[{role:'assistant',text:'Draft ready'}],status:'Ready'});
  const report='e444b4a1-b277-42f6-bc53-88b1fe43b9ce';
  assert.equal(snapshotForPanel({quillReportId:report}).quillReportId,report);
  assert.equal(snapshotForPanel({quillReportId:'https://other.example/report'}).quillReportId,undefined);
});

test('a worksheet source only links to its canonical YouTube watch page', () => {
  const worksheetThreadId = '12345678-1234-1234-1234-123456789abc';
  const url = 'https://www.youtube.com/watch?v=a0b1C2d3_-Z';
  const video = {title:'Water cycle', url};
  const delayed = snapshotForPanel({taskId:'task',worksheetState:'delayed',worksheetThreadId,worksheetAssignmentId:worksheetThreadId});
  assert.equal(delayed.worksheetState,'delayed');
  assert.equal(delayed.worksheetThreadId,worksheetThreadId);
  assert.equal(delayed.worksheetAssignmentId,undefined);
  assert.equal(delayed.working,undefined);
  const snapshot = worksheetVideo => snapshotForPanel({worksheetThreadId, worksheetVideo});
  assert.deepEqual(snapshot({...video, transcript:'omitted'}).worksheetVideo, video);
  assert.equal(snapshot({title:' ',url}).worksheetVideo, undefined);
  for (const href of ['javascript:alert(1)', url.replace('youtube.com', 'youtube.com.example'),
    url + '&next=elsewhere', url.slice(0,-1), url + '/elsewhere']) {
    assert.equal(snapshot({...video,url:href}).worksheetVideo, undefined);
  }
  assert.equal(snapshotForPanel({worksheetVideo:video}).worksheetVideo, undefined);
  assert.equal(snapshot(undefined).worksheetThreadId, worksheetThreadId);
});

test('resource operations can be injected without closures and refuse origin changes', () => {
  for (const operation of [searchResourcePage, reviewResourcePage]) {
    const injected = new Function('location', 'return ('+operation.toString()+')')({origin:'https://other.test'});
    assert.equal(injected('https://school.test','fractions').error, 'The attached tab changed. Click the Lulia icon on the resource again.');
  }
});

test('a resource search uses the exact supported instructional option and rejects stale choices', () => {
  const origin = 'https://course.test';
  const subject = {name:'subject', tagName:'SELECT', value:'science',
    options:[{text:'Science',value:'science'},{text:'Mathematics',value:'math'}]};
  const searchField = {name:'q',type:'search',getClientRects:() => [1]};
  const form = {method:'get',action:origin+'/search',elements:[searchField,subject],getAttribute:() => 'search'};
  searchField.form = form;
  const doc = {querySelector:() => ({querySelectorAll:() => []}), querySelectorAll:() => [searchField]};
  const injected = new Function('location','document','return (' + searchResourcePage.toString() + ')')({origin,href:origin+'/course'}, doc);
  const offered = injected(origin,'drainage');
  assert.equal(offered.unique,false);
  assert.equal(offered.filters[0].name,'subject');
  assert.equal(injected(origin,'fractions',{subject:'math'}).matches[0].url,origin+'/search?subject=math&q=fractions');
  assert.ok(injected(origin,'fractions',{subject:'unlisted'}).error);
  form.elements.push({type:'hidden',name:'sesskey',value:'private'});
  assert.deepEqual(injected(origin,'fractions').matches,[]);
});
