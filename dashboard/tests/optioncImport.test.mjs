import assert from 'node:assert/strict';
import test from 'node:test';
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
