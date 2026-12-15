import assert from 'node:assert/strict';
import test from 'node:test';
import vm from 'node:vm';
import { luliaBookmarkHref } from '../src/lib/luliaBookmark.mjs';
import { optioncCsv, optioncMessage } from '../src/lib/optioncImport.mjs';

const destination = {};
const nonce = '6d19d92a-765a-4137-bd41-0295de353802';
const report = {
  className: 'Sixth Grade Math',
  columns: [{ title: 'Fractions, part "A"', points: 10, date: '2026-12-01' }, { title: 'Decimals', points: null, date: null }],
  rows: [{ name: 'Rivera, Mia', scores: ['0', '85%'] }, { name: 'Chen, Sam', scores: ['9.5', ''] }],
};

test('generates an in-memory CSV with exact assignment metadata, zeroes and blank cells', () => {
  const [heading, first, second] = optioncCsv(report).split('\r\n');
  const [name, ...columns] = [...heading.matchAll(/"((?:[^"]|"")*)"(?:,|$)/g)].map((match) => match[1].replaceAll('""', '"'));
  assert.equal(name, 'Student Name');
  assert.deepEqual(columns.map((column) => JSON.parse(column)), [
    ['Fractions, part "A"', 10, '2026-12-01'], ['Decimals', null, null],
  ]);
  assert.equal(first, '"Rivera, Mia","0","85%"');
  assert.equal(second, '"Chen, Sam","9.5",""');
});

test('Reader hands off only recognized assignment categories and keeps older headers intact', () => {
  const incoming = { ...report, columns: [{ ...report.columns[0], category: 'homework' }, report.columns[1]] };
  const event = { origin: 'https://nextgensms.optionc.com', source: destination,
    data: { type: 'lulia-optionc-grades', nonce, via: 'extension', report: incoming } };
  assert.equal(optioncMessage(event, destination, nonce), event.data);
  const [line] = optioncCsv(incoming).split('\r\n');
  const fields = [...line.matchAll(/"((?:[^"]|"")*)"(?:,|$)/g)].slice(1).map(m => JSON.parse(m[1].replaceAll('""', '"')));
  assert.deepEqual(fields, [['Fractions, part "A"', 10, '2026-12-01', 'homework'], ['Decimals', null, null]]);
  incoming.columns[0].category = 'unknown';
  assert.equal(optioncMessage(event, destination, nonce), null);
});

test('accepts only the expected OptionC opener, channel and bounded score data', () => {
  const event = { origin: 'https://nextgen.optionc.com', source: destination,
    data: { type: 'lulia-optionc-grades', nonce, bookmark: 7, report } };
  assert.deepEqual(optioncMessage(event, destination, nonce), event.data);
  for (const changed of [
    { ...event, origin: 'https://optionc.com.example.com' },
    { ...event, origin: 'http://nextgen.optionc.com' },
    { ...event, source: {} },
    { ...event, data: { ...event.data, nonce: 'other' } },
    { ...event, data: { ...event.data, report: { ...report, rows: [{ name: 'Mia', scores: ['0'] }] } } },
    { ...event, data: { ...event.data, report: { ...report, rows: [{ name: 'Mia', scores: ['4', '=A1'] }] } } },
  ]) assert.equal(optioncMessage(changed, destination, nonce), null);
});

test('reads visible students and leaves hidden or conflicting assignment metadata unconfirmed', () => {
  function cell(innerText, dataset = {}, { hidden = false, children } = {}) {
    return {
      innerText, dataset, colSpan: 1, rowSpan: 1, nodeType: 1,
      childNodes: children ?? [{ nodeType: 3, nodeValue: innerText }],
      getClientRects: () => hidden ? [] : [{}],
      closest: () => hidden ? {} : null,
      getAttribute: () => null,
      querySelector: () => children?.find((child) => child.nodeType === 1 && child.closest()) ?? null,
      querySelectorAll: () => [],
    };
  }
  const student = cell('Mia Rivera Hidden', {}, {
    children: [{ nodeType: 3, nodeValue: 'Mia Rivera' }, cell('Hidden', {}, { hidden: true })],
  });
  const row = (cells) => Object.assign(cell(''), { cells });
  const table = Object.assign(cell(''), { id: 'tblGradebook', rows: [
    row([
      cell('Student'), cell('Quiz (20 pts)', { assignmentTitle: 'Quiz', pointsPossible: '10' }),
      cell('Counting out of 10', { assignmentTitle: 'Counting out of 10' }),
    ]),
    row([cell('Points possible'), cell('20'), cell('10', {}, { hidden: true })]),
    row([student, cell('75%'), cell('0')]),
  ] });
  const origin = 'https://lulialessonlab.com';
  let accept, received;
  const popup = { postMessage: (message) => { received = JSON.parse(JSON.stringify(message.report)); } };
  vm.runInNewContext(decodeURIComponent(luliaBookmarkHref(origin).slice('javascript:'.length)), {
    document: { getElementById: () => null, querySelector: () => null, querySelectorAll: (selector) => selector === 'table' ? [table] : [] },
    location: { hostname: 'nextgensms.optionc.com', protocol: 'https:' },
    window: { open: () => popup, addEventListener: (_, handler) => { accept = handler; }, removeEventListener() {} },
    getComputedStyle: () => ({ visibility: 'visible' }), crypto: { randomUUID: () => nonce },
    setTimeout: () => 1, clearTimeout() {},
  });
  accept({ source: popup, origin, data: { type: 'lulia-optionc-ready', nonce } });
  assert.deepEqual(received.columns, [
    { title: 'Quiz', points: null, date: null }, { title: 'Counting out of 10', points: null, date: null },
  ]);
  assert.deepEqual(received.rows, [{ name: 'Mia Rivera', scores: ['75%', '0'] }]);
});

test('Reader grade directions stay on the requested site and page', async () => {
  const { luliaBookmarkCode } = await import('../src/lib/luliaBookmark.mjs');
  const script = action => luliaBookmarkCode('https://lulialessonlab.com', 'extension', action);
  const context = { location:new URL('https://nextgensms.optionc.com/gradebook'),
    document: { querySelector: () => null } };
  assert.equal(vm.runInNewContext(script('fill_grades'),context),'unsupported');
  context.document.querySelector = s => s === 'table#tblAssignmentGrades input.points' ? {} : null;
  assert.equal(vm.runInNewContext(script('import_grades'),context),'unsupported');
  context.location = new URL('https://www.ixl.com/analytics/score-grid');
  assert.equal(vm.runInNewContext(script('fill_grades'),context),'unsupported');
});
