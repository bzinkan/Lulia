// Against a local dashboard with Playwright available: node scripts/smoke-classroom-alerts.mjs http://localhost:3000
// All API responses are fixtures. No Google account, teacher records or grading services are used.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { createRequire } from 'node:module';

const { chromium } = createRequire(import.meta.url)('playwright');
const app = new URL(process.argv[2] || 'http://localhost:3000');
assert.ok(app.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(app.hostname));
const teacher = { teacher_id: randomUUID(), name: 'Fixture Teacher', email: 'teacher@example.test', onboarding_complete: true };
const science = randomUUID(), math = randomUUID();
const classes = [
  { class_id: science, name: 'Science Lab', grade_level: '5', subject: 'Science' },
  { class_id: math, name: 'Math Lab', grade_level: '5', subject: 'Mathematics' },
];
const assignment = { title: 'Cell Structure Slides', course: 'Science Lab', course_id: '22', coursework_id: '33',
  kind: 'slides', total: 2, turned_in: 1, graded: 1, approved: 1, assignment_id: randomUUID() };
const work = '/integrations/google/classroom/work';
const detail = work + '/22/33';
const cors = { 'access-control-allow-origin': app.origin, 'access-control-allow-credentials': 'true',
  'access-control-allow-headers': 'content-type,x-lulia-client,x-lulia-csrf,x-lulia-browser-task',
  'access-control-allow-methods': 'GET,POST,PUT,OPTIONS', 'access-control-expose-headers': 'x-lulia-csrf',
  'x-lulia-csrf': 'fixture-binding' };
const errors = [], edits = [];
let enabled = false, pending = false, stopped = false, graded = false;
const paper = { submission_id: randomUUID(), review_state: 'approved', earned: 9, possible: 10 };
const watchState = () => enabled ? { pending: Number(pending), version: 'opaque', failed: false,
  until: stopped ? null : new Date(Date.now() + 86400000).toISOString(), last_checked: null } : null;

async function intercept(route) {
  const request = route.request(), url = new URL(request.url());
  if (!url.pathname.startsWith('/api/v1/')) return url.origin === app.origin ? route.continue() : route.abort();
  const method = request.method(), path = url.pathname.slice('/api/v1'.length);
  const send = json => route.fulfill({ json, headers: cors });
  if (method === 'OPTIONS') return route.fulfill({ status: 204, headers: cors });
  const id = url.searchParams.get('class_id');
  if (method !== 'GET') {
    const body = request.postDataJSON();
    assert.equal(body.class_id, science);
    if (method === 'PUT' && path === work + '/watch') {
      enabled = body.enabled;
      edits.push(enabled ? 'on' : 'off');
      return send({ watch_enabled: enabled });
    }
    if (method === 'PUT' && path === detail + '/watch') {
      edits.push(body.action);
      if (body.action === 'dismiss') {
        assert.equal(body.version, 'opaque');
        pending = false;
      }
      stopped = body.action === 'stop';
      return send({ watch_enabled: enabled, watch: watchState() });
    }
    assert.equal(path, detail + '/papers/new/grade', 'Only grade the new work');
    assert.equal(method, 'POST');
    assert.equal(body.only_new, true);
    edits.push('grade');
    pending = false;
    graded = true;
    return send({ status: 'graded' });
  }
  if (path === '/auth/me') return send(teacher);
  if (path === '/classes/') return send({ classes });
  if (path === '/config') return send({ product_mode: 'launch', browser_assistant_enabled: false });
  if (path === '/teacher-calendar/days') return send({ days: [] });
  if (path === '/lulia/today') return send({
    items: [], later: [], elsewhere: [], note: { headline: 'Today', lines: [] },
    waiting: { papers: Number(graded && id === science) },
    classroom_watching: enabled && id === science,
    classroom_alerts: enabled && id === science && pending ? [{ ...assignment, pending: 1, late: 1, resubmitted: 1 }] : [],
  });
  if (path === '/submissions') return send({ submissions: [] });
  if (path.startsWith('/gradebook/classes/')) return send({
    columns: [], students: [], summary: { missing: 0, under: [] }, settings: {}, terms: [],
  });
  if (path === '/integrations/google') {
    const provider = { enabled: true, connected: true };
    return send({ providers: { classroom: provider, drive: provider } });
  }
  if (path === work || path === detail) {
    assert.equal(id, science);
    const watch = watchState();
    const common = { watch_enabled: enabled, class_name: 'Science Lab' };
    if (path === work) return send({ ...common, linked: true, work: [{ ...assignment, watch }] });
    return send({ ...common, ...assignment, watch, max_points: 10, papers: [
      { id: 'other', student_id: 'a', status: 'ready', turned_in: false, name: 'Still writing' },
      { id: 'new', student_id: 'b', name: 'Student B', late: true, returned: false, turned_in: true,
        status: pending ? 'changed' : 'graded', new_submission: pending ? 'resubmitted' : null, paper },
    ] });
  }
  return send({});
}

const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || undefined, headless: true });
try {
  const page = await browser.newPage({ viewport: { width: 1536, height: 950 }, serviceWorkers: 'block' });
  page.setDefaultTimeout(20000);
  page.setDefaultNavigationTimeout(120000);
  await page.route('**/*', intercept);
  page.on('pageerror', e => { errors.push(e.message); console.error(e.stack); });
  const go = path => page.goto(new URL(path, app).href, { waitUntil: 'domcontentloaded' });
  const press = name => page.getByRole('button', { name, exact: true }).click();
  const alerts = page.getByRole('region', { name: '1 new Classroom submission' });
  const capture = async name => {
    if (process.env.SMOKE_SCREENSHOTS) await page.screenshot({ path: process.env.SMOKE_SCREENSHOTS + '/' + name + '.png' });
  };
  await go('/grades/classroom');
  await press('Turn on for this class');
  await page.getByRole('button', { name: 'Turn off for this class' }).waitFor();
  await go('/dashboard');
  await page.getByRole('heading', { name: 'Today', exact: true }).waitFor();
  assert.equal(await alerts.count(), 0);
  pending = true;
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
  await alerts.getByText('Resubmitted late').waitFor();
  const panel = page.locator('aside[aria-label="Lulia"]');
  if (await panel.isVisible()) {
    await panel.getByRole('link', { name: '1 new Classroom submission' }).waitFor();
    assert.doesNotMatch(await panel.textContent(), /Nothing is waiting|You are caught up/);
  }
  await capture('dashboard');
  const grades = page.locator('#teacher-sidebar a[href="/grades"]');
  assert.match(await grades.textContent(), /1 new Classroom submission/);
  await page.getByRole('tab', { name: /Math Lab/ }).click();
  await alerts.waitFor({ state: 'hidden' });
  assert.doesNotMatch(await grades.textContent(), /Classroom submission/);
  await page.getByRole('tab', { name: /Science Lab/ }).click();
  await alerts.waitFor();
  await grades.click();
  await page.getByRole('heading', { name: 'Grades', exact: true }).waitFor();
  await capture('grades');
  await page.setViewportSize({ width: 390, height: 844 });
  if (await page.locator('aside[aria-label="Lulia"]').isVisible()) await press('Close Lulia');
  assert.ok(await alerts.evaluate(el => el.scrollWidth <= el.clientWidth), 'Mobile alerts overflow');
  await capture('grades-phone');
  await alerts.getByRole('link', { name: /Cell Structure Slides/ }).click();
  await page.waitForURL('**/grades/classroom?course=22&work=33');
  await page.getByRole('button', { name: 'Mark as reviewed' }).waitFor();
  await capture('work-phone');
  await press('Mark as reviewed');
  await page.getByText(/Marked as reviewed/).waitFor();
  assert.deepEqual(edits, ['on', 'dismiss']);
  await press('Stop checking');
  await press('Check for 30 days');
  await press('Extend 30 days');
  pending = true;
  await press('Check again');
  await page.setViewportSize({ width: 1536, height: 950 });
  await page.getByRole('button', { name: 'Grade 1 new submission' }).waitFor();
  await capture('work');
  await press('Grade 1 new submission');
  await page.getByText('1 paper graded.', { exact: true }).waitFor();
  await grades.getByText(/1 paper to review/).waitFor({ state: 'attached' });
  assert.doesNotMatch(await grades.textContent(), /Classroom submission/);
  await go('/grades/classroom');
  await press('Turn off for this class');
  await page.getByRole('button', { name: 'Turn on for this class' }).waitFor();
  assert.deepEqual(edits, ['on', 'dismiss', 'stop', 'start', 'extend', 'grade', 'off']);
  assert.deepEqual(errors, []);
  console.log('Classroom alerts passed on Today, Grades and Grade from Classroom, including mobile and class changes.');
} finally {
  await browser.close();
}
