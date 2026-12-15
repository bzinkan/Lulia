// Exercise the actual dashboard review page using a fictional Reader handoff and simulated API.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { READER_STORE_ID, SCORE_TABLE_CLAIM } from '../src/lib/scoreTableImport.mjs';

const { chromium } = createRequire(import.meta.url)('playwright');
const dashboard = process.argv[2];
if (!dashboard) throw new Error('Pass the local dashboard URL.');
const browser = await chromium.launch({ executablePath: process.env.CHROME_BINARY || undefined, headless: true });
const id = 'b9142d3d-78a6-43c1-a635-8189553d8dba';
const classId = 'test-class';
const report = { title: 'Fractions quiz', partial: true, skipped: 0, rows: [
  ['Jordan Reed', '0/10'], ['Maya Flint', 'Excused'], ['Robin Moss', '7/10'],
] };

try {
  const page = await browser.newPage();
  await page.addInitScript(({ report, id, store, claim }) => {
    window.chrome ||= {};
    window.chrome.runtime = {
      sendMessage(extensionId, message, callback) {
        callback(extensionId === store && message.type === claim && message.id === id ? report : null);
      },
    };
  }, { report, id, store: READER_STORE_ID, claim: SCORE_TABLE_CLAIM });
  const classRow = { class_id: classId, name: 'Practice Math', grade_level: '6', subject: 'Math' };
  const roster = [{ student_id: 's1', name: 'Jordan Reed' }, { student_id: 's2', name: 'Maya Flint' }];
  const reading = {
    reader_table: true, site: 'Score table', layout: 'wide', more_columns: 0, class: classRow, roster, conflicts: [],
    people: [{ key: 'p1', name: 'Jordan Reed', student_id: 's1', how: 'same' },
      { key: 'p2', name: 'Maya Flint', student_id: 's2', how: 'same' }, { key: 'p3', name: 'Robin Moss', student_id: null }],
    columns: [{ id: 'c1', title: report.title, heading: report.title, kind: 'fraction', out_of: 10,
      sure: true, plain: false, default: true, values: { p1: '0/10', p2: 'Excused', p3: '7/10' } }],
    fillable: [
      { key: 'c:one', title: report.title, due_date: '2026-11-04', category: 'quiz', imported: true, points_possible: 10 },
      { key: 'c:two', title: report.title, due_date: '2026-12-04', category: 'quiz', imported: true, points_possible: 10 },
    ],
  };
  let previews = 0;
  const saved = [];
  await page.route('**/*', async route => {
    const url = new URL(route.request().url());
    if (!url.pathname.startsWith('/api/v1/')) {
      return url.origin === new URL(dashboard).origin ? route.continue() : route.abort();
    }
    const cors = { 'access-control-allow-origin': new URL(dashboard).origin, 'access-control-allow-methods': 'GET,POST,PUT,OPTIONS',
      'access-control-allow-credentials':'true', 'access-control-expose-headers':'x-lulia-csrf',
      'x-lulia-csrf':'fixture-binding','access-control-allow-headers':'content-type,x-lulia-client,x-lulia-csrf,x-lulia-browser-task' };
    const method = route.request().method();
    if (method === 'OPTIONS') return route.fulfill({ status: 204, headers: cors });
    let json = {};
    if (url.pathname === '/api/v1/auth/me') json = { teacher_id: 'fixture-teacher', name: 'Teacher',
      onboarding_complete: true, tier: 'free' };
    if (url.pathname === '/api/v1/config') json = { product_mode: 'launch', reader_score_table_mode: 'pilot' };
    if (url.pathname === '/api/v1/classes/') json = { classes: [classRow] };
    if (url.pathname === '/api/v1/submissions') json = [];
    if (url.pathname === '/api/v1/gradebook/classes/' + classId) json = {
      class: classRow, columns: [], students: roster.map(student => ({ ...student, missing: [], cells: {} })),
      terms: [], settings: {}, summary: { under: [], missing: 0 },
    };
    if (url.pathname === '/api/v1/gradebook/classes/' + classId + '/score-file/read') {
      assert.equal(method, 'POST');
      const multipart = route.request().postData();
      if (multipart.includes('Gradebook.csv')) {
        return route.fulfill({ headers: cors, json: {
          optionc_export: true, site: 'OptionC', layout: 'wide', class: classRow, roster, fillable: [],
          people: reading.people.slice(0, 2),
          columns: [{ id: 'c1', title: 'Decimals', heading: '[2026-11-04] Decimals', date: '2026-11-04',
            category: 'homework', kind: 'number', out_of: 5, worth: 5, sure: true, plain: true, default: true, values: { p1: '0' } }],
        } });
      }
      for (const expected of ['reader-table', 'Fractions quiz', '"Jordan Reed","0/10"']) assert.ok(multipart.includes(expected));
      previews++;
      json = reading;
    }
    if (url.pathname === '/api/v1/gradebook/classes/' + classId + '/score-file') {
      assert.equal(method, 'PUT');
      saved.push(route.request().postDataJSON());
      json = { site: 'Score table', columns: [{ key: 'c:two', filled: 1, kept: 0 }] };
    }
    return route.fulfill({ json, headers: cors });
  });
  await page.goto(dashboard + '/grades/score-table#' + id);
  const chooseClass = page.getByLabel('Import into this Lulia class');
  await chooseClass.selectOption(classId);
  await page.getByRole('button', { name: 'Review scores' }).click();
  const dialog = page.getByRole('dialog', { name: 'Review score table' });
  await dialog.getByRole('cell', { name: /^0 \/ 10\b/ }).waitFor();
  await dialog.getByRole('cell', { name: /^Excused\b/ }).waitFor();
  await dialog.getByText('No student selected', { exact: true }).waitFor();
  assert.equal(previews, 1);
  assert.equal(saved.length, 0);
  await dialog.getByRole('button', { name: 'Cancel', exact: true }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Close without saving' }).click();
  await dialog.waitFor({ state: 'hidden' });
  assert.equal(saved.length, 0);
  await page.getByRole('button', { name: 'Review scores' }).click();
  await dialog.getByLabel('Gradebook column it goes into').selectOption({ label: 'Update: Fractions quiz · 2026-12-04 · Quizzes' });
  await dialog.getByRole('button', { name: /^Import 1 column/ }).click();
  await page.getByText('Scores imported into', { exact: false }).waitFor();
  assert.equal(previews, 2);
  assert.equal(saved.length, 1);
  assert.equal(saved[0].source, 'reader-table');
  assert.equal(saved[0].mark_missing, false);
  assert.equal(saved[0].columns[0].column_key, 'c:two');
  assert.deepEqual(saved[0].columns[0].cells.map(cell => cell.student_id), ['s1', 's2']);
  console.log('Dashboard score-table review, cancel, and explicit save passed with fictional data.');

  await page.goto(dashboard + '/grades?view=gradebook');
  await page.getByRole('button', { name: 'Import scores from a file' }).click();
  const upload = page.getByRole('dialog', { name: 'Import scores from a file' });
  await upload.locator('input[type=file]').setInputFiles({
    name: 'Gradebook.csv', mimeType: 'text/csv',
    buffer: Buffer.from(',C*,Decimals\nIncluded in C *?,,Yes\nCategory:,,Homework\nDue Date:,,11/04/2026\nTotal Points:,,5\nAverage:,,0\nJordan Reed,,0 0.00%\nMaya Flint,,H'),
  });
  const optionc = page.getByRole('dialog', { name: 'Import OptionC grades into Lulia' });
  await optionc.getByRole('cell', { name: /^0 \/ 5\b/ }).waitFor();
  await optionc.getByText('No update', { exact: true }).waitFor();
  assert.equal(await optionc.getByLabel('Kind of work for Decimals').inputValue(), 'homework');
  assert.equal(await optionc.getByText('Mark them missing').count(), 0);
  assert.equal(saved.length, 1, 'Selecting a file only previews it');
  await optionc.getByRole('button', { name: /^Import 1 column/ }).click();
  await optionc.waitFor({ state: 'hidden' });
  assert.equal(saved.length, 2);
  assert.equal(saved[1].site, 'OptionC');
  assert.equal(saved[1].mark_missing, false);
  assert.equal(saved[1].columns[0].title, 'Decimals');
  assert.equal(saved[1].columns[0].category, 'homework');
  assert.equal(saved[1].columns[0].due_date, '2026-11-04');
  assert.deepEqual(saved[1].columns[0].cells, [{ student_id: 's1', raw: '0' }]);
  console.log('OptionC file review preserved zero, skipped a hidden entry and waited for explicit import.');
} finally {
  await browser.close();
}
