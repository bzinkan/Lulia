import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';

// Extend smoke-classroom-alerts.mjs with fixture-only dismissal requests.
export async function runDismissalSmoke({ page, science, math, go, cors, capture }) {
  const assignment = (title, extra = {}) => ({
    course_id: '22', coursework_id: randomUUID(), title, version: randomUUID(), pending: 1, ...extra,
  });
  const first = assignment('Cell models', { late: 1 });
  const quiz = assignment('Diffusion quiz', { source: 'forms' });
  const other = assignment('Number lines');
  const batch = [
    quiz, assignment('Microscopes', { source: 'slides', needs_access: 2, pending: 0 }),
    assignment('Field journal'), assignment('Food webs', { source: 'slides', consent_required: true, pending: 0 }),
  ];
  let rows = [first, ...batch];
  const calls = [];
  const release = Promise.withResolvers();
  const todayPath = '**/api/v1/lulia/today?**';
  const dismissPath = '**/api/v1/integrations/google/classroom/work/dismiss';
  await page.route(todayPath, route => {
    if (route.request().method() !== 'GET') return route.fallback();
    const id = new URL(route.request().url()).searchParams.get('class_id');
    return route.fulfill({ headers: cors, json: {
      items: [], later: [], elsewhere: [], note: { headline: 'Today', lines: [] }, waiting: { papers: 1 },
      classroom_watching: true, classroom_alerts: id === science ? rows : id === math ? [other] : [],
    } });
  });
  await page.route(dismissPath, async route => {
    if (route.request().method() === 'OPTIONS') return route.fallback();
    assert.equal(route.request().method(), 'PUT');
    const body = route.request().postDataJSON();
    assert.deepEqual(Object.keys(body).sort(), ['class_id', 'versions']);
    assert.equal(body.class_id, science);
    calls.push(body.versions);
    if (calls.length === 1) return route.fulfill({ status: 503, headers: cors, json: {} });
    if (calls.length === 2) await release.promise;
    if (calls.length === 3) {
      // The quiz changed after the teacher saw the list. Its new version must survive.
      rows = rows.map(row => row === quiz ? { ...quiz, pending: 2, version: randomUUID() } : row);
    }
    const count = rows.length;
    rows = rows.filter(row => !body.versions.includes(row.version));
    const dismissed = count - rows.length;
    return route.fulfill({ headers: cors, json: { dismissed, changed: body.versions.length - dismissed } });
  });

  await page.setViewportSize({ width: 1536, height: 950 });
  await go('/dashboard');
  const region = page.locator('section[aria-labelledby="new-classroom-work"]');
  const dismiss = title => region.getByRole('button', { name: 'Dismiss alert for ' + title, exact: true });
  const all = region.getByRole('button', { name: 'Dismiss all', exact: true });
  const grades = page.locator('#teacher-sidebar a[href="/grades"]');
  await dismiss(first.title).waitFor();
  await capture('dismiss-today');
  await dismiss(first.title).click();
  await region.getByRole('alert').filter({ hasText: /couldn’t dismiss/ }).waitFor();
  assert.equal(rows.length, 5);
  await dismiss(first.title).click();
  await region.locator('button:disabled').first().waitFor();
  assert.equal(await region.locator('button:enabled').count(), 0);
  release.resolve();
  await dismiss(first.title).waitFor({ state: 'hidden' });
  assert.equal(new URL(page.url()).pathname, '/dashboard');
  assert.deepEqual(calls, [[first.version], [first.version]]);
  assert.match(await grades.textContent(), /1 paper to review and 1 new Classroom submission and 1 new quiz response/);
  await page.getByRole('tab', { name: /Math Lab/ }).click();
  await dismiss(other.title).waitFor();
  assert.equal(await region.getByRole('alert').count(), 0);
  await page.getByRole('tab', { name: /Science Lab/ }).click();
  await dismiss(quiz.title).waitFor();
  await grades.click();
  await page.getByRole('heading', { name: 'Grades', exact: true }).waitFor();
  await page.setViewportSize({ width: 390, height: 844 });
  if (await page.locator('aside[aria-label="Lulia"]').isVisible()) {
    await page.getByRole('button', { name: 'Close Lulia' }).click();
  }
  await region.getByText('1 more assignment').waitFor();
  assert.equal(await region.locator('details[open]').count(), 0);
  assert.ok(await region.evaluate(el => el.scrollWidth <= el.clientWidth), 'Mobile alert controls overflow');
  await capture('dismiss-grades-phone');
  await all.click();
  await region.getByText(/One alert changed/).waitFor();
  assert.deepEqual(calls[2], batch.map(row => row.version));
  await region.getByRole('heading', { name: '2 new quiz responses' }).waitFor();
  assert.equal(await region.getByRole('link', { name: /Diffusion quiz/ }).count(), 1);
  assert.match(await grades.textContent(), /1 paper to review and 2 new quiz responses/);
  const updated = rows[0].version;
  await dismiss(quiz.title).click();
  await region.waitFor({ state: 'hidden' });
  assert.deepEqual(calls[3], [updated]);
  assert.equal(rows.length, 0);
  assert.match(await grades.textContent(), /1 paper to review/);
  assert.doesNotMatch(await grades.textContent(), /quiz responses/);
  await page.unroute(todayPath);
  await page.unroute(dismissPath);
  console.log('Classroom dismissals passed on Today and Grades, including hidden, stale and permission-only rows.');
}
