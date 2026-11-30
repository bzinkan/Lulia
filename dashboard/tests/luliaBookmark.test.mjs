import assert from 'node:assert/strict';
import test from 'node:test';
import vm from 'node:vm';
import { FILL_SOURCE } from '../src/lib/schoolFill.mjs';
import { IXL_READER_SOURCE } from '../src/lib/ixlGrid.mjs';
import { LULIA_BOOKMARK_NAME, luliaBookmarkHref } from '../src/lib/luliaBookmark.mjs';

const LULIA = 'https://lulialessonlab.com';
const code = (href) => decodeURIComponent(href.slice('javascript:'.length));

test('one bookmark, one line of code, carrying both the IXL reader and Lulia Fill', () => {
  const href = luliaBookmarkHref(LULIA);
  assert.equal(LULIA_BOOKMARK_NAME, '🟧 Lulia');
  assert.ok(href.startsWith('javascript:(function lulia() {'));
  assert.ok(!/\n/.test(href), 'one line');
  assert.doesNotThrow(() => new Function(code(href)));
  assert.ok(code(href).includes("var LULIA = 'https://lulialessonlab.com'"), 'the reading goes to this Lulia only');
  assert.ok(code(href).includes('function fillFromLulia()') && code(href).includes('function luliaIxl()'));
  assert.doesNotMatch(FILL_SOURCE + IXL_READER_SOURCE, /\.submit\(|\bfetch\(|XMLHttpRequest/, 'it saves nothing and sends nothing but the hand-over');
  // Chrome keeps a bookmark address up to 2 MB; this only catches the bookmark growing by accident.
  assert.ok(href.length < 24000, `the bookmark is ${href.length} characters`);
  assert.ok(code(href).includes('function luliaHmh()'), 'it reads HMH Ed too (Phase 106)');
  assert.throws(() => luliaBookmarkHref('javascript:alert(1)'));
});

// Which part runs is decided by the page: IXL reads, everywhere else fills.
function run(hostname, { grades = false } = {}) {
  const opened = [];
  const appended = [];
  const alerts = [];
  const element = () => {
    const el = { style: {}, setAttribute() {}, remove() {}, parentNode: null, innerHTML: '', onclick: null,
      querySelector: (sel) => (sel === '.lf-body' ? body : sel === '.lf-close' || sel === '.lf-go' ? { onclick: null } : sel === '.lf-text' ? { value: '' } : null) };
    const body = { set innerHTML(v) { el.said = v; } };
    return el;
  };
  const document = {
    getElementById: () => null,
    createElement: element,
    querySelector: (sel) => (sel === '#tblAssignmentGrades' && grades ? { querySelectorAll: () => [] } : null),
    querySelectorAll: () => [],
    body: { appendChild: (el) => appended.push(el), innerText: '' },
  };
  const window = { open: (url) => { opened.push(url); return { postMessage() {} }; }, addEventListener() {}, removeEventListener() {},
    alert: (m) => alerts.push(m) };
  const context = vm.createContext({ window, document, location: { hostname, pathname: '/analytics/score-grid' }, navigator: {},
    setTimeout: () => 0, Event: class {} });
  vm.runInContext(code(luliaBookmarkHref(LULIA)), context);
  return { opened, appended, alerts };
}

test('on IXL the bookmark reads; on a grades page it fills; elsewhere it says which pages it works on', () => {
  const ixl = run('www.ixl.com');
  assert.equal(ixl.appended.some((el) => /Lulia/.test(el.said || '')), false, 'IXL never gets the fill panel');
  assert.match(ixl.alerts[0] || '', /Score Grid/, 'an IXL page with no grid loaded says so (the reader ran)');

  const optionc = run('school.optionc.com', { grades: true });
  assert.deepEqual(optionc.opened, [], 'a grades page opens nothing');
  assert.match(optionc.appended[0].said, /Paste the scores you copied in Lulia/);

  const hmh = run('www.hmhco.com');
  assert.equal(hmh.appended.some((el) => /Lulia/.test(el.said || '')), false, 'HMH never gets the fill panel');
  assert.match(hmh.alerts[0] || '', /HMH Discover/, 'an HMH page that is not a program or a lesson says which pages it reads');

  const elsewhere = run('www.example.org');
  assert.match(elsewhere.appended[0].said, /grades page first .* or your IXL Score Grid, then click Lulia again/);
});
