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
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: async text => { window.copied = text; } } });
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
      { key: 'c:one', title: report.title, due_date: '2026-11-04', category: 'quiz', imported: true, points_possible: 10, review_token: '1'.repeat(64), marks: {} },
      { key: 'c:two', title: report.title, due_date: '2026-12-04', category: 'quiz', imported: true, points_possible: 10, review_token: '1'.repeat(64), marks: {} },
    ],
  };
  let previews = 0;
  const saved = [];
  const science = { class_id: 'science-class', name: '6th Grade Science', grade_level: '6', subject: 'Science' };
  const grades = {
    className: 'Science 6',
    columns: Array.from({ length: 6 }, (_, i) => ({ title: 'Lab ' + (i + 1), points: 10, date: '2026-12-10' })),
    rows: [{ name: 'Jordan Reed', scores: ['0', '1', '2', '3', '4', '5'] },
      { name: 'Maya Flint', scores: ['', '9', '9', '9', '9', '9'] }],
  };
  const classPreviews = [];
  const column = { key: 'c:math', title: 'Unit quiz', possible: 10, category: 'quiz', counts: true, kind: 'added' };
  const school = '/api/v1/gradebook/classes/' + classId + '/school';
  let readerFill = true;
  let viewed = 0;
  let stalePreview = true;
  const context = page.context();
  await context.route('**/*', async route => {
    const url = new URL(route.request().url());
    if (url.origin === 'https://fixture.optionc.com') {
      return route.fulfill({ contentType: 'text/html', body: `
        <button onclick="window.open('${dashboard}/grades/optionc#${id}')">Review in Lulia</button>
        <script>
          addEventListener('message', e => {
            if (e.origin === '${new URL(dashboard).origin}' && e.data?.type === 'lulia-optionc-ready' && e.data.nonce === '${id}') {
              e.source.postMessage({ type: 'lulia-optionc-grades', via: 'extension', nonce: '${id}',
                report: ${JSON.stringify(grades)} }, e.origin);
            }
          });
        </script>` });
    }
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
    if (url.pathname === '/api/v1/classes/') json = { classes: [classRow, science] };
    if (url.pathname === '/api/v1/submissions') json = [];
    if (url.pathname === '/api/v1/gradebook/classes/' + classId) json = {
      class: classRow, columns: saved.length >= 2 ? [column] : [], students: roster.map(student => ({ ...student, missing: [], cells: {} })),
      terms: [], settings: {}, summary: { under: [], missing: 0 },
    };
    if (url.pathname === school) json = { system: 'optionc', systems: [{ id: 'optionc', label: 'OptionC', short: 'OptionC' }] };
    if (decodeURIComponent(url.pathname) === school + '/columns/' + column.key) {
      const value = ++viewed === 1 ? '7' : '8';
      json = { system: 'optionc', class: classRow, column, short: 'OptionC', file: false,
        bookmark: true, reader_grade_fill: readerFill, list: 'lulia', sending: 2, without: 0,
        rows: [{ name: 'Jordan Reed', value: '0' }, { name: 'Maya Flint', value }],
        copy: '0\n' + value, tips: ['Fastest: press Copy for Lulia Fill here.'] };
    }
    if (url.pathname === '/api/v1/gradebook/classes/' + science.class_id + '/score-file/read') {
      assert.equal(method, 'POST');
      classPreviews.push(route.request().postData());
      if (stalePreview) {
        stalePreview = false;
        return route.fulfill({ headers: cors, json: { ...reading, optionc_export: true } });
      }
      return route.fulfill({ headers: cors, json: {
        optionc_export: true, site: 'OptionC', layout: 'wide', class: science, roster, fillable: [],
        people: reading.people.slice(0, 2),
        columns: grades.columns.map(({ title, date }, i) => ({
          id: 'c' + i, title, date, heading: '[' + date + '] ' + title, category: 'classwork',
          kind: 'number', out_of: 10, worth: 10, sure: true, plain: true, default: true,
          values: { p1: grades.rows[0].scores[i], p2: grades.rows[1].scores[i] },
        })),
      } });
    }
    if (url.pathname === '/api/v1/gradebook/classes/' + science.class_id + '/score-file') {
      assert.equal(method, 'PUT');
      saved.push(route.request().postDataJSON());
      return route.fulfill({ headers: cors, json: { site: 'OptionC', columns: saved.at(-1).columns } });
    }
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
  assert.equal(previews, 0);
  await page.getByRole('button', { name: 'Review scores' }).click();
  const inline = page.getByRole('region', { name: 'Review scores' });
  await inline.getByRole('cell', { name: /^0 \/ 10\b/ }).waitFor();
  await inline.getByRole('cell', { name: /^Excused\b/ }).waitFor();
  await inline.getByText('No student selected', { exact: true }).waitFor();
  assert.equal(previews, 1);
  assert.equal(saved.length, 0);
  await inline.getByRole('button', { name: 'Cancel', exact: true }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Close without saving' }).click();
  await inline.waitFor({ state: 'hidden' });
  assert.equal(saved.length, 0);
  await page.getByRole('button', { name: 'Review scores' }).click();
  await inline.getByText(/already has an assignment/).waitFor();
  await inline.getByLabel('Destination for Fractions quiz').selectOption({ label: 'Update · Fractions quiz · 2026-12-04 · Quizzes' });
  await inline.getByRole('button', { name: /^Import 1 assignment/ }).click();
  await page.getByText('Scores imported into', { exact: false }).waitFor();
  assert.equal(previews, 2);
  assert.equal(saved.length, 1);
  assert.equal(saved[0].source, 'reader-table');
  assert.equal(saved[0].mark_missing, false);
  assert.equal(saved[0].columns[0].column_key, 'c:two');
  assert.equal(saved[0].columns[0].review_token, '1'.repeat(64));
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

  await page.getByRole('button', { name: /Unit quiz/ }).click();
  await page.getByRole('button', { name: 'Send to school gradebook' }).click();
  const copyForReader = page.getByRole('button', { name: 'Copy for Reader', exact: true });
  await copyForReader.waitFor();
  const send = page.getByRole('dialog', { name: /Send .*Unit quiz.* to OptionC/ });
  const fallback = send.getByRole('button', { name: 'Copy for the bookmark' });
  const schoolHelp = send.locator('summary').filter({ hasText: /school/i });
  const bookmarkSetup = send.locator('a[href="/settings#bookmark"]');
  assert.equal(await fallback.count(), 0);
  assert.equal(await bookmarkSetup.isVisible(), false);
  assert.equal(await send.locator('a[draggable="true"]').count(), 0);
  await send.getByText('Preview grades', { exact: true }).waitFor();
  await page.getByText('Fill grades', { exact: true }).waitFor();
  await copyForReader.click();
  await page.getByText(/destination or grades changed/).waitFor();
  assert.equal(await page.evaluate(() => window.copied), undefined, 'A stale preview cannot copy grades');
  await copyForReader.click();
  const spreadsheet = page.getByRole('button', { name: 'Copy for a spreadsheet', exact: true });
  await page.waitForFunction(() => Boolean(window.copied));
  assert.match(await page.evaluate(() => window.copied), /^Lulia scores\tUnit quiz\t10\tPractice Math\t.*\treader-fill\nJordan Reed\t0\nMaya Flint\t8$/);
  await spreadsheet.click();
  await page.waitForFunction(() => window.copied === '0\n8');
  assert.equal(await page.getByText(/Copy for Lulia Fill/).count(), 0);
  await schoolHelp.click();
  await bookmarkSetup.waitFor();
  await fallback.click();
  await page.waitForFunction(() => window.copied.includes('reader-fill'));
  assert.equal(await page.evaluate(() => localStorage.getItem('lulia.bookmark')), null, 'Copying does not imply setup');
  await schoolHelp.click();
  assert.equal(await fallback.count(), 0);

  // A switch between preview and copy must not authorize Reader or write new clipboard content.
  const beforePause = await page.evaluate(() => window.copied);
  readerFill = false;
  await copyForReader.click();
  await send.getByText(/destination or grades changed/).waitFor();
  assert.equal(await page.evaluate(() => window.copied), beforePause);
  assert.equal(await copyForReader.count(), 0);
  assert.equal(await fallback.count(), 0);
  await schoolHelp.click();
  await fallback.click();
  await page.waitForFunction(() => window.copied.includes('reader-paused'));
  assert.equal(await page.evaluate(() => window.copied), beforePause.replace('reader-fill', 'reader-paused'));
  assert.equal(await page.evaluate(() => localStorage.getItem('lulia.bookmark')), null);
  console.log('Reader is the default. The school fallback respects rollout changes and keeps the original grade protections.');

  await page.goto('https://fixture.optionc.com');
  const opened = context.waitForEvent('page');
  await page.getByRole('button', { name: 'Review in Lulia' }).click();
  const incoming = await opened;
  const target = incoming.getByLabel('Import into this Lulia class');
  await target.waitFor();
  assert.equal(await target.inputValue(), science.class_id);
  assert.equal(classPreviews.length, 0, 'The class suggestion alone cannot send a grade file');
  await incoming.getByRole('button', { name: 'Review scores' }).click();
  const review = incoming.getByRole('region', { name: 'Review scores' });
  await review.getByText(/class or report changed/).waitFor();
  assert.equal(await review.getByRole('button', { name: /^Import / }).count(), 0);
  await review.getByRole('button', { name: 'Change class' }).click();
  assert.equal(await target.inputValue(), science.class_id);
  await incoming.getByRole('button', { name: 'Review scores' }).click();
  await review.getByRole('button', { name: 'Import 6 assignments' }).waitFor();
  assert.equal(classPreviews.length, 2);
  assert.ok(classPreviews[0].includes('OptionC bookmark grades.csv'));
  assert.equal(saved.length, 2);
  await review.getByText(/11 scores · 1 skipped/).waitFor();
  await review.getByRole('checkbox', { name: 'Import Lab 2' }).uncheck();
  await review.getByRole('button', { name: 'Import 5 assignments' }).click();
  await incoming.getByText('Scores imported into', { exact: false }).waitFor();
  assert.equal(saved.length, 3);
  assert.deepEqual(saved[2].columns.map(c => c.title), ['Lab 1', 'Lab 3', 'Lab 4', 'Lab 5', 'Lab 6']);
  assert.deepEqual(saved[2].columns[0].cells, [{ student_id: 's1', raw: '0' }]);
  console.log('OptionC suggested one class, waited for review, and saved only the confirmed assignments.');
} finally {
  await browser.close();
}
