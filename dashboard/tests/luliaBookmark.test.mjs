import assert from 'node:assert/strict';
import test from 'node:test';
import vm from 'node:vm';
import { FILL_SOURCE } from '../src/lib/schoolFill.mjs';
import { IXL_READER_SOURCE } from '../src/lib/ixlGrid.mjs';
import { OPTIONC_READER_SOURCE } from '../src/lib/optioncImport.mjs';
import {
  BOOKMARK_CHANGES, BOOKMARK_VERSION_KEY, LULIA_BOOKMARK_NAME, LULIA_BOOKMARK_READY, LULIA_BOOKMARK_VERSION, bookmarkHere, keepBookmark,
  bookmarkCard, bookmarkPurpose, luliaBookmarkHref, newSince, sawBookmark,
} from '../src/lib/luliaBookmark.mjs';

const LULIA = 'https://lulialessonlab.com';
const code = (href) => decodeURIComponent(href.slice('javascript:'.length));

test('one bookmark, one line of code, carrying the readers and Lulia Fill', () => {
  const href = luliaBookmarkHref(LULIA);
  assert.equal(LULIA_BOOKMARK_NAME, '🟧 Lulia');
  assert.ok(href.startsWith('javascript:(function lulia() {'));
  assert.ok(!/\n/.test(href), 'one line');
  assert.doesNotThrow(() => new Function(code(href)));
  assert.ok(code(href).includes("var LULIA = 'https://lulialessonlab.com'"), 'the reading goes to this Lulia only');
  assert.ok(code(href).includes('function fillFromLulia()') && code(href).includes('function luliaIxl()'));
  assert.ok(code(href).includes('function luliaOptionC()'));
  assert.doesNotMatch(FILL_SOURCE + IXL_READER_SOURCE + OPTIONC_READER_SOURCE, /\.submit\(|\bfetch\(|XMLHttpRequest/, 'it saves nothing and sends nothing but the hand-over');
  // Chrome keeps a bookmark address up to 2 MB; this only catches the bookmark growing by accident.
  assert.ok(href.length < 36000, `the bookmark is ${href.length} characters`);
  assert.ok(code(href).includes('function luliaHmh()'), 'it reads HMH Ed too (Phase 106)');
  assert.throws(() => luliaBookmarkHref('javascript:alert(1)'));
});

const storage = (items = {}) => ({ items, getItem: (k) => (k in items ? items[k] : null), setItem: (k, v) => { items[k] = String(v); } });

test('the bookmark carries its own version to Lulia, and each version says what is new in it', () => {
  const js = code(luliaBookmarkHref(LULIA));
  assert.equal((js.match(new RegExp(`Number\\('${LULIA_BOOKMARK_VERSION}'\\)`, 'g')) || []).length, 4, 'HMH, IXL and both OptionC paths');
  assert.ok(!js.includes('__LULIA_VERSION__') && !js.includes('__LULIA_ORIGIN__'));
  assert.ok(js.includes("type: 'lulia-hmh-hello', version: 3, bookmark: VERSION") && js.includes("type: 'lulia-ixl-grid', bookmark: VERSION"));
  assert.equal(BOOKMARK_CHANGES[0][0], LULIA_BOOKMARK_VERSION, 'the newest version says what is new');
  assert.equal(newSince(LULIA_BOOKMARK_VERSION).length, 0);
  assert.deepEqual(newSince(LULIA_BOOKMARK_VERSION - 1), [BOOKMARK_CHANGES[0][1]]);
});

test('Lulia knows which bookmark a computer really has', () => {
  const s = storage();
  assert.deepEqual(bookmarkHere(s), { onBar: false, version: 0, old: false });
  keepBookmark(s, true);
  assert.deepEqual(bookmarkHere(s), { onBar: true, version: LULIA_BOOKMARK_VERSION, old: false });
  // The old one was left on the bar beside the new, and it is the one that was clicked: it says nothing about itself.
  assert.deepEqual(sawBookmark(s, undefined), { onBar: true, version: 5, old: true });
  assert.deepEqual(sawBookmark(s, LULIA_BOOKMARK_VERSION), { onBar: true, version: LULIA_BOOKMARK_VERSION, old: false });
  assert.equal(sawBookmark(s, 'six').old, true, 'only a number counts');
  keepBookmark(s, false);
  assert.equal(bookmarkHere(s).onBar, false);
  assert.equal(bookmarkHere(storage({ [LULIA_BOOKMARK_READY]: '1' })).old, true, 'set up before versions were kept');
  assert.equal(sawBookmark(storage({ [LULIA_BOOKMARK_READY]: '1', [BOOKMARK_VERSION_KEY]: '4' }), undefined).version, 4);
  assert.deepEqual(bookmarkHere(null), { onBar: false, version: 0, old: false }, 'private mode');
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
  const context = vm.createContext({ window, document, location: { protocol: 'https:', hostname, pathname: '/analytics/score-grid' }, navigator: {},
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
  assert.match(run('school.optionc.com').alerts[0], /class Gradebook in OptionC/);

  const hmh = run('www.hmhco.com');
  assert.equal(hmh.appended.some((el) => /Lulia/.test(el.said || '')), false, 'HMH never gets the fill panel');
  assert.match(hmh.alerts[0] || '', /Open HMH Ed/, 'an HMH address outside HMH Ed says to open HMH Ed');

  const elsewhere = run('www.example.org');
  assert.match(elsewhere.appended[0].said, /grades page first .* or your IXL Score Grid, then click Lulia again/);
});

test('the card names only the sites this teacher uses, and all of them when none is known', () => {
  assert.equal(bookmarkPurpose({ ixl: true, hmh: false, optionc: false }), 'One bookmark for IXL scores.');
  assert.equal(bookmarkPurpose({ ixl: true, hmh: false, optionc: true }), 'One bookmark for IXL scores and OptionC grades.');
  assert.equal(bookmarkPurpose({ ixl: false, hmh: true, optionc: false }), 'One bookmark for HMH lessons and student book pages.');
  const all = 'One bookmark for IXL scores, HMH lessons and student book pages, and OptionC grades.';
  assert.equal(bookmarkPurpose({ ixl: true, hmh: true, optionc: true }), all);
  for (const unknown of [null, false, undefined, { ixl: false, hmh: false, optionc: false }]) assert.equal(bookmarkPurpose(unknown), all);
});

test('a teacher who uses none of its sites gets one line; the card comes when it is wanted', () => {
  const none = { ixl: false, hmh: false, optionc: false };
  const notHere = { onBar: false, version: 0, old: false };
  assert.equal(bookmarkCard({ sites: none, here: notHere }), 'line');
  assert.equal(bookmarkCard({ sites: { ...none, optionc: true }, here: notHere }), 'card');
  assert.equal(bookmarkCard({ sites: none, here: { onBar: true, version: 6, old: false } }), 'card');   // it is on this bar
  assert.equal(bookmarkCard({ sites: none, here: notHere, opened: true }), 'card');                      // Get the bookmark
  assert.equal(bookmarkCard({ sites: none, here: notHere, cameFor: true }), 'card');                     // an "update it" link
  assert.equal(bookmarkCard({ sites: false, here: notHere }), 'card');                                   // sites unreadable
  assert.equal(bookmarkCard({ sites: null, here: notHere }), 'wait');                                    // still reading
  assert.equal(bookmarkCard({ sites: none, here: null }), 'wait');
  assert.equal(bookmarkCard({ sites: null, here: null, cameFor: true }), 'card');
});
