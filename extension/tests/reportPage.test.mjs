import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { readReportPage } from '../reportPage.mjs';
import { parseHtml } from './miniDom.mjs';

const fixture = (name) => readFileSync(new URL('../fixtures/' + name, import.meta.url), 'utf8');
const page = (body, title = 'Test page') => parseHtml(`<!DOCTYPE html><html><head><title>${title}</title></head><body>${body}</body></html>`);

test('reads the saved IXL Score Grid: title, filters and the whole grid', () => {
  const reading = readReportPage(parseHtml(fixture('ixl-score-grid.html')));
  assert.equal(reading.title, 'Score grid | IXL Analytics');
  assert.deepEqual(reading.headings, ['Reports', 'Score grid']);
  assert.deepEqual(reading.fields, [
    { label: 'Class', value: 'Room 12 Math' },
    { label: 'Grade', value: 'Fifth grade' },
    { label: 'Date range', value: 'Nov 1, 2026 – Nov 21, 2026' },
  ]);
  assert.deepEqual(reading.table.headers, ['Skill', 'Avery Brooks', 'Jordan Kim', 'Maya Ortiz', 'Noah Patel', 'Sofia Reyes', 'Liam Walsh', 'Class average']);
  assert.equal(reading.table.rows.length, 6);
  assert.deepEqual(reading.table.rows[0], ['A. Place values and number sense', '', '', '', '', '', '', '']);
  // The hidden tooltip in the first cell is not part of the score.
  assert.deepEqual(reading.table.rows[1], ['A.1 Place values', '100', '85', '72', '64', '90', '', '82']);
  assert.deepEqual(reading.table.rows[5], ['B.7 Multiply fractions', '88', '', '79', '52', '100', '45', '73']);
  assert.equal(reading.cut, false);
});

test('hidden text never becomes a filter', () => {
  const reading = readReportPage(parseHtml(fixture('ixl-score-grid.html')));
  assert.ok(!reading.fields.some((field) => field.value.includes('Room 14')));
});

test('reads an ARIA grid built from divs', () => {
  const reading = readReportPage(page(`
    <h2>Activity Analysis</h2>
    <div role="grid">
      <div role="rowgroup">
        <div role="row"><span role="columnheader">Student</span><span role="columnheader">Score (%)</span></div>
      </div>
      <div role="rowgroup">
        <div role="row"><span role="rowheader"><a>Avery Brooks</a></span><span role="gridcell"><b>83%</b></span></div>
        <div role="row" hidden><span role="rowheader">Hidden Row</span><span role="gridcell">10%</span></div>
        <div role="row"><span role="rowheader">Jordan Kim</span><span role="gridcell">91%</span></div>
      </div>
    </div>`));
  assert.deepEqual(reading.table, { headers: ['Student', 'Score (%)'], rows: [['Avery Brooks', '83%'], ['Jordan Kim', '91%']] });
});

test('picks the largest data table and skips layout tables', () => {
  const reading = readReportPage(page(`
    <table role="presentation"><tr><td>Menu</td><td>Help</td></tr><tr><td>A</td><td>B</td></tr>
      <tr><td>C</td><td>D</td></tr><tr><td>E</td><td>F</td></tr><tr><td>G</td><td>H</td></tr></table>
    <table><tr><th>Student</th><th>Score</th></tr><tr><td>Avery Brooks</td><td>4</td></tr></table>
    <table><tr><th>Student</th><th>Score</th><th>Points possible</th></tr>
      <tr><td>Avery Brooks</td><td>4</td><td>10</td></tr><tr><td>Jordan Kim</td><td>9</td><td>10</td></tr></table>`));
  assert.deepEqual(reading.table.headers, ['Student', 'Score', 'Points possible']);
  assert.equal(reading.table.rows.length, 2);
});

test('a table with no thead takes its leading header rows and drops repeated headers', () => {
  const reading = readReportPage(page(`
    <table>
      <tr><th colspan="2">Week of Nov 3</th></tr>
      <tr><th>Student</th><th>Score</th></tr>
      <tr><td>Avery Brooks</td><td>8</td></tr>
      <tr><th>Student</th><th>Score</th></tr>
      <tr style="display:none"><td>Hidden Learner</td><td>1</td></tr>
      <tr><td></td><td></td></tr>
      <tr><td>Jordan Kim</td><td>6</td></tr>
    </table>`));
  assert.deepEqual(reading.table, { headers: ['Student', 'Score'], rows: [['Avery Brooks', '8'], ['Jordan Kim', '6']] });
});

test('row headers inside the body are data, not the header row', () => {
  const reading = readReportPage(page(`
    <table>
      <tr><th>Skill</th><th>Avery Brooks</th></tr>
      <tr><th scope="row">A.1 Place values</th><td>90</td></tr>
    </table>`));
  assert.deepEqual(reading.table.rows, [['A.1 Place values', '90']]);
});

test('labels come from aria-label, aria-labelledby and definition lists, and only known labels count', () => {
  const reading = readReportPage(page(`
    <span id="period-label">Time period</span>
    <select aria-labelledby="period-label"><option>This week</option><option selected>Last 30 days</option></select>
    <select aria-label="Roster"><option selected>Room 12 Math</option></select>
    <select aria-label="Sort by"><option selected>Last name</option></select>
    <dl><dt>Assignment:</dt><dd>Water cycle quiz</dd><dt>Teacher</dt><dd>Ms. Rivera</dd></dl>
    <p>Students: 24</p>
    <p>Note: names are private</p>
    <table><tr><th>Student</th><th>Score</th></tr><tr><td>Avery Brooks</td><td>8</td></tr></table>`));
  assert.deepEqual(reading.fields, [
    { label: 'Time period', value: 'Last 30 days' },
    { label: 'Roster', value: 'Room 12 Math' },
    { label: 'Assignment', value: 'Water cycle quiz' },
    { label: 'Students', value: '24' },
  ]);
});

test('a page with no table returns no table', () => {
  const reading = readReportPage(page('<h1>Score grid</h1><p>Choose a class to see scores.</p>'));
  assert.equal(reading.table, null);
  assert.deepEqual(reading.headings, ['Score grid']);
});

test('very long reports are cut at 400 rows and say so', () => {
  const rows = Array.from({ length: 450 }, (_, index) => `<tr><td>Learner Number${String.fromCharCode(65 + (index % 26))}</td><td>${index % 100}</td></tr>`).join('');
  const reading = readReportPage(page(`<table><thead><tr><th>Student</th><th>Score</th></tr></thead><tbody>${rows}</tbody></table>`));
  assert.equal(reading.table.rows.length, 400);
  assert.equal(reading.cut, true);
});

test('the reader is one self-contained function, as executeScript needs', () => {
  // executeScript sends only the function's own source into the tab.
  const copy = new Function('return ' + readReportPage.toString())();
  const reading = copy(parseHtml(fixture('ixl-score-grid.html')));
  assert.equal(reading.table.rows.length, 6);
});

test('sparse column indices preserve the student owning the score', () => {
  const grid = page('<div role="grid"><div role="row"><b role="columnheader">Skill</b><b role="columnheader">Avery Brooks</b><b role="columnheader">Jordan Kim</b></div><div role="row"><b role="rowheader">A.1 Ratios</b><b role="gridcell" aria-colindex="3">93</b></div></div>');
  assert.deepEqual(readReportPage(grid).table.rows[0], ['A.1 Ratios', '', '93']);
});

test('rejects overlapping indices or row spans before assigning a score', () => {
  const grid = page('<div role="grid"><div role="row"><b role="columnheader">Skill</b><b role="columnheader">Jordan Kim</b></div><div role="row"><b role="rowheader">A.1 Ratios</b><b role="gridcell" aria-colindex="1">93</b></div></div>');
  assert.equal(readReportPage(grid).table, null);
  const table = page('<table><tr><th>Skill</th><th>Jordan Kim</th></tr><tr><td rowspan="2">A.1 Ratios</td><td>33</td></tr><tr><td>44</td></tr></table>');
  assert.equal(readReportPage(table).table, null);
});
