import assert from 'node:assert/strict';
import test from 'node:test';
import { growthReportHref, quillReportHref, quillReportName, enabledReportFolders } from '../src/lib/growthReportLinks.mjs';

test('Quill import and exact receipt both identify the class, source, and reporting period', () => {
  assert.equal(quillReportHref('class1'), '/classes/class1?tab=reports&provider=quill&import=1');
  assert.equal(quillReportHref('class2', 'report-1'), '/classes/class2?tab=reports&provider=quill&report=report-1');
  const fact = {dateFrom:'2026-10-01', dateTo:'2026-11-10', method:'csv', skill:'Punctuation'};
  assert.match(quillReportName(fact), /Quill export · Punctuation · Oct 1.*Nov 10, 2026/);
  assert.match(quillReportName({...fact,method:'teacher'}), /Quill class totals/);
  assert.equal(growthReportHref('class1',{reportId:'r2'}), '/dashboard/growth-reports?class=class1&report=r2');
});

test('Quill and IXL folders respect independent provider and teacher gates', () => {
  const config = {browserAssistantEnabled:true,approvedProviders:['ixl','quill'],approvedReportModes:{ixl:[],quill:['lessons']}};
  assert.deepEqual(enabledReportFolders(config), ['quill']);
  assert.deepEqual(enabledReportFolders({...config,browserAssistantEnabled:false}), []);
  assert.deepEqual(enabledReportFolders({...config,approvedReportModes:{ixl:['growth'],quill:['grades']}}), ['ixl']);
});
