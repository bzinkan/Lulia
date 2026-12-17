import assert from 'node:assert/strict';

// Run last from smoke-classroom-alerts.mjs. Every student and response is synthetic.
export async function runGradebookSmoke({ page, science, go, cors }) {
  const key = 's:deck';
  const column = { key, assignment_id: 'deck', title: 'Planet slides', kind: 'sheet', classroom: true,
    category: 'classwork', possible: 10, counts: true, to_grade: 1 };
  const row = (id, cell) => ({ student_id: id, name: `Student ${id}`, cells: { [key]: cell },
    missing: cell.state === 'missing' ? [key] : [] });
  const students = [
    row('A', { state: 'missing', auto: true }),
    row('B', { state: 'missing', auto: true }),
    row('C', { state: 'missing', auto: false }),
    row('D', { state: 'turned_in' }),
    row('E', { state: 'ready', submission_id: 'review', earned: 9, possible: 10 }),
  ];
  const first = Promise.withResolvers(), delayed = Promise.withResolvers();
  const lookups = [];
  await page.route(`**/api/v1/gradebook/classes/${science}`, route => {
    if (route.request().method() !== 'GET') return route.fallback();
    const missing = students.filter(s => s.missing.length);
    return route.fulfill({ headers: cors, json: {
      class: { class_id: science, name: 'Science Lab' }, columns: [column], students,
      settings: { missing_counts_zero: true }, terms: [],
      summary: { missing: missing.length, missing_students: missing.map(s => s.name), under: [], waiting: { ready: 1 } },
    } });
  });
  await page.route('**/api/v1/integrations/google/classroom/work/student-copy?**', async route => {
    if (route.request().method() !== 'GET') return route.fallback();
    const params = new URL(route.request().url()).searchParams;
    assert.equal(params.get('class_id'), science);
    assert.equal(params.get('assignment_id'), 'deck');
    const id = params.get('student_id');
    lookups.push(id);
    if (id === 'A') await first.promise;
    if (id === 'D') await delayed.promise;
    // Simulate the persisted observation and the server's recalculated averages.
    if (id === 'A' || id === 'B') {
      const student = students.find(s => s.student_id === id);
      student.cells[key] = { state: id === 'A' ? 'turned_in' : 'slides_ready' };
      student.missing = [];
      student.overall = id === 'A' ? 95 : 84;
      column.to_grade++;
    }
    return route.fulfill({ headers: cors, json: { kind: 'slides', status: 'found', turned_in: ['A', 'C'].includes(id),
      slides_complete: id === 'B', url: 'https://docs.google.com/presentation/d/example/edit' } });
  });

  await page.setViewportSize({ width: 1400, height: 960 });
  await go('/grades');
  const cell = id => page.locator(`[data-cell="${id}|${key}"]`);
  const dialog = page.getByRole('dialog');
  const points = dialog.getByRole('textbox', { name: 'Points' });
  const summary = page.locator('.fn-grade-stat').filter({ has: page.getByText('Missing', { exact: true }) });
  const close = () => page.keyboard.press('Escape');
  await summary.getByRole('button', { name: /Show only them/ }).click();
  await cell('A').click();
  await dialog.getByText('Checking Classroom…').waitFor();
  assert.doesNotMatch(await dialog.innerText(), /Not turned in/);
  await points.fill('7.5');
  first.resolve();
  await dialog.getByText('Turned in on Classroom, not graded yet.', { exact: true }).waitFor();
  assert.doesNotMatch(await dialog.innerText(), /Not turned in/);
  assert.equal(await cell('A').innerText(), 'Turned in');
  const firstRow = page.getByRole('row').filter({ has: cell('A') });
  await firstRow.getByText('95%', { exact: true }).waitFor();
  assert.doesNotMatch(await firstRow.innerText(), /1 missing/);
  assert.match(await summary.innerText(), /2 papers/);
  assert.equal(await points.inputValue(), '7.5');
  assert.ok(await points.evaluate(el => el === document.activeElement));
  await points.fill('');
  await points.press('Enter');
  await dialog.getByText('Answers found in Slides. Not turned in on Classroom.').waitFor();
  assert.equal(await cell('B').innerText(), 'Answers found');
  await page.getByRole('row').filter({ has: cell('B') }).getByText('84%', { exact: true }).waitFor();
  assert.match(await summary.innerText(), /1 paper/);
  await close();
  await cell('C').click();
  await dialog.getByText('Turned in on Classroom.', { exact: true }).waitFor();
  assert.match(await dialog.innerText(), /You marked it missing/);
  assert.equal(await cell('C').innerText(), 'Missing');
  await close();

  // A late answer for D must not replace E's draft in Review.
  await summary.getByRole('button', { name: /Show everyone/ }).click();
  const request = page.waitForRequest(r => r.method() === 'GET' && r.url().includes('student_id=D'));
  await cell('D').click();
  await request;
  await points.press('Enter');
  await dialog.getByText(/Approve it in Review/).waitFor();
  const response = page.waitForResponse(r => r.request().method() === 'GET' && r.url().includes('student_id=D'));
  delayed.resolve();
  await response;
  await dialog.getByRole('link', { name: 'Open paper' }).waitFor();
  assert.equal(await cell('E').innerText(), '9/10');
  assert.doesNotMatch(await dialog.innerText(), /turned in/i);
  assert.deepEqual(lookups, ['A', 'B', 'C', 'D']);
  await close();
  console.log('Gradebook checks passed for live and stale copies, answers in Slides, Missing counts, teacher marks and Review.');
}
