// Against a local dashboard with Playwright available: node scripts/smoke-classroom-alerts.mjs http://localhost:3000
// All API responses are fixtures. No Google account, teacher records or grading services are used.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { createRequire } from 'node:module';
import { runGradebookSmoke } from './smoke-gradebook-copy.mjs';
import { runDismissalSmoke } from './smoke-classroom-dismissals.mjs';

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
const quiz = { ...assignment, title: 'Cells Quiz', kind: 'form', coursework_id: '44', assignment_id: randomUUID(),
  total: 4, turned_in: 0, responses: 4 };
const quizPath = work + '/22/44';
const cors = { 'access-control-allow-origin': app.origin, 'access-control-allow-credentials': 'true',
  'access-control-allow-headers': 'content-type,x-lulia-client,x-lulia-csrf,x-lulia-browser-task',
  'access-control-allow-methods': 'GET,POST,PUT,OPTIONS', 'access-control-expose-headers': 'x-lulia-csrf',
  'x-lulia-csrf': 'fixture-binding' };
const errors = [], edits = [];
let enabled = false, pending = false, stopped = false, graded = false;
let direct = false, failed = true;
let consent = true, blocked = true, slidesFailed = true;
const answers = new Set();
const ungraded = new Set(['initial', 'returned', 'unplaced']);
const settings = () => ({ watch_enabled: enabled, forms_watch_enabled: direct });
const slidesSettings = () => ({ slides_watch_enabled: true, slides_consent_required: consent });
const paper = { submission_id: randomUUID(), review_state: 'approved', earned: 9, possible: 10 };
const watchState = () => ({ source: 'slides', automatic: true, until: null, last_checked: null,
  pending: Number(pending) + answers.size, direct: answers.size, late: Number(pending), resubmitted: Number(pending),
  needs_access: Number(!consent && blocked), failed: !consent && slidesFailed, version: 'opaque' });
const quizWatch = () => enabled ? { version: 'quiz', pending: 0, last_checked: null,
  until: stopped ? null : new Date(Date.now() + 86400000).toISOString(),
  ...(direct && { source: 'forms', shared: true, failed, pending: ungraded.size }) } : null;

function quizDetail() {
  const loose = ungraded.has('unplaced') ? [{ response_id: 'r1', name: 'Sam' }] : [];
  const matched = ['initial', 'returned', 'unplaced'].map(id => {
    const open = ungraded.has(id), again = id === 'returned', placed = id !== 'unplaced';
    return { id, name: id, student_id: id, returned: again, turned_in: false,
      status: !open ? 'graded' : !placed ? 'no_response' : again ? 'changed' : 'ready',
      new_submission: direct && open && placed ? (again ? 'resubmitted' : 'new') : null,
      paper: again || !open ? paper : null };
  });
  return { ...quiz, watch: quizWatch(), form: { opened: true, loose, elsewhere: [] },
    papers: [...matched, { id: 'older', student_id: 'old', name: 'Earlier', status: 'ready', turned_in: true }] };
}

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
    if (method === 'PUT' && path === work + '/slides-consent') {
      assert.deepEqual(body, { class_id: science });
      assert.equal(consent, true, 'Permission should only be requested once');
      consent = false;
      edits.push('agree');
      return send(slidesSettings());
    }
    if (method === 'PUT' && path === work + '/watch') {
      assert.equal(typeof body.forms_enabled, 'boolean');
      if (!enabled || !body.enabled) assert.equal(body.forms_enabled, false, 'Classroom alone cannot grant Forms consent');
      edits.push(enabled === body.enabled ? (body.forms_enabled ? 'forms-on' : 'forms-off') : (body.enabled ? 'on' : 'off'));
      enabled = body.enabled;
      direct = body.forms_enabled;
      return send(settings());
    }
    if (method === 'POST' && path.startsWith(quizPath + '/papers/')) {
      const target = path.split('/').at(-2);
      assert.equal(direct, true);
      if (target === 'unplaced') assert.equal(body.response_id, 'r1');
      else assert.equal(body.only_new, true);
      assert.ok(ungraded.delete(target), 'Do not grade unrelated or already graded responses');
      return send({ status: 'graded' });
    }
    if (method === 'PUT' && path === detail + '/watch') {
      assert.equal(body.action, 'dismiss', 'Automatic Slides checks cannot be stopped or extended');
      edits.push(body.action);
      assert.equal(body.version, 'opaque');
      pending = false;
      return send({ watch_enabled: enabled, watch: watchState() });
    }
    if (method === 'PUT' && path === quizPath + '/watch') {
      edits.push(body.action);
      stopped = body.action === 'stop';
      return send({ watch_enabled: enabled, watch: quizWatch() });
    }
    assert.ok(path.startsWith(detail + '/papers/'));
    assert.equal(method, 'POST');
    assert.equal(body.only_new, true);
    const target = path.split('/').at(-2);
    if (target === 'new') {
      assert.ok(pending);
      pending = false;
    } else assert.ok(answers.delete(target), 'Grade only new work, not partial or unchanged copies');
    edits.push('grade-' + target);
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
    classroom_watching: !consent && id === science,
    classroom_alerts: id === science ? [
      ...(consent || blocked || pending || answers.size ? [{ ...assignment, ...watchState(), consent_required: consent }] : []),
      ...(direct && ungraded.size ? [{ ...quiz, ...quizWatch(), resubmitted: Number(ungraded.has('returned')) }] : []),
    ] : [],
  });
  if (path === '/submissions') return send({ submissions: [] });
  if (path.startsWith('/gradebook/classes/')) return send({
    columns: [], students: [], summary: { missing: 0, under: [] }, settings: {}, terms: [],
  });
  if (path === '/integrations/google') {
    const provider = { enabled: true, connected: true };
    return send({ providers: { classroom: provider, drive: provider } });
  }
  if (path === work || path === detail || path === quizPath) {
    assert.equal(id, science);
    const watch = watchState();
    const common = { ...settings(), ...slidesSettings(), class_name: 'Science Lab' };
    if (path === work) return send({ ...common, linked: true, work: [{ ...assignment, watch }, { ...quiz, watch: quizWatch() }] });
    if (path === quizPath) return send({ ...common, ...quizDetail() });
    return send({ ...common, ...assignment, watch, max_points: 10, papers: [
      { id: 'other', student_id: 'a', status: blocked ? 'needs_file' : 'ready', file_ids: ['copy'], turned_in: false, name: 'Still writing' },
      { id: 'new', student_id: 'b', name: 'Student B', late: true, returned: false, turned_in: true,
        status: pending ? 'changed' : 'graded', new_submission: pending ? 'resubmitted' : null, paper },
      ...['typed', 'edited'].map(id => ({ id, student_id: id, name: id, returned: id === 'edited',
        turned_in: false, direct_submission: answers.has(id), status: !answers.has(id) ? 'graded' : id === 'edited' ? 'changed' : 'ready',
        new_submission: answers.has(id) ? (id === 'edited' ? 'resubmitted' : 'new') : null })),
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
  const formsOption = page.getByRole('checkbox', { name: 'Check Google Forms directly for this class' });
  const capture = async name => {
    if (process.env.SMOKE_SCREENSHOTS) await page.screenshot({ path: process.env.SMOKE_SCREENSHOTS + '/' + name + '.png' });
  };
  await go('/privacy');
  await page.getByText(/older assignments, regardless of when you graded them/).waitFor();
  await go('/settings');
  await page.getByRole('link', { name: 'Review Slides checks and quiz alerts' }).waitFor();
  await page.getByText(/Daily sync settings below are separate/).waitFor();
  await page.getByText(/includes older assignments/).waitFor();
  await go('/grades/classroom?course=22&work=33');
  await page.getByRole('button', { name: 'Agree and continue' }).waitFor();
  await page.getByText('Waiting for permission to check answers').waitFor();
  assert.equal(await page.getByText('Checking hourly').count(), 0);
  await go('/dashboard');
  const permission = page.getByRole('region', { name: 'Review Slides permissions' });
  await permission.getByRole('link', { name: /Cell Structure Slides/ }).click();
  await page.getByRole('heading', { name: 'Review automatic Slides checks' }).waitFor();
  await page.getByText(/includes older assignments/).waitFor();
  assert.equal(await page.getByRole('link', { name: 'privacy policy', exact: true }).first().getAttribute('href'), '/privacy');
  assert.deepEqual(edits, []);
  await capture('slides-consent');
  await press('Agree and continue');
  await page.getByRole('heading', { name: 'Automatic Slides checks', exact: true }).waitFor();
  await page.getByRole('button', { name: 'Turn on quiz alerts' }).waitFor();
  await page.getByRole('button', { name: /Cell Structure Slides.*Google Drive access needed/ }).waitFor();
  const retry = page.getByText(/couldn’t check some copies and will try again automatically/);
  await retry.waitFor();
  await go('/dashboard');
  const access = page.getByRole('region', { name: 'Google Drive access needed', exact: true });
  await access.getByText('Google Drive access needed for 1 copy').waitFor();
  assert.doesNotMatch(await access.textContent(), /turned in|answer boxes filled|new Classroom submission/i);
  await go('/grades');
  await access.getByRole('link', { name: /Cell Structure Slides/ }).click();
  await page.getByText(/Google Drive access needed for 1 copy/).waitFor();
  await retry.waitFor();
  assert.equal(await page.getByText(/couldn’t check Classroom/).count(), 0);
  await page.getByRole('button', { name: 'Choose the copy' }).waitFor();
  await page.getByText(/hourly Slides checks also read answer boxes/).waitFor();
  assert.equal(await page.getByRole('button', { name: /30 days|Stop checking|Agree and continue/ }).count(), 0);
  await capture('slides-blocked');
  blocked = false;
  slidesFailed = false;
  await press('Check again');
  await retry.waitFor({ state: 'hidden' });
  await page.getByText(/Google Drive access needed for 1 copy/).waitFor({ state: 'hidden' });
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
  assert.deepEqual(edits, ['agree', 'dismiss']);
  pending = true;
  await press('Check again');
  await page.setViewportSize({ width: 1536, height: 950 });
  await page.getByRole('button', { name: 'Grade 1 new submission' }).waitFor();
  await capture('work');
  await press('Grade 1 new submission');
  await page.getByText('1 paper graded.', { exact: true }).waitFor();
  await grades.getByText(/1 paper to review/).waitFor({ state: 'attached' });
  assert.doesNotMatch(await grades.textContent(), /Classroom submission/);
  answers.add('typed');
  answers.add('edited');
  await go('/dashboard');
  const copies = page.getByRole('region', { name: '2 Slides copies with new answers' });
  await copies.getByRole('link', { name: /Cell Structure Slides/ }).click();
  await page.getByText(/Students may still be editing/).waitFor();
  assert.equal(await page.getByText('Answers filled in', { exact: true }).count(), 2);
  assert.equal(await page.getByText('Not turned in', { exact: true }).count(), 3);
  await capture('slides-answers');
  await press('Grade 2 copies with new work');
  await page.getByText('2 papers graded.', { exact: true }).waitFor();
  assert.equal(answers.size, 0);
  await go('/grades/classroom');
  await press('Turn on quiz alerts');
  await page.getByRole('button', { name: 'Turn off quiz alerts' }).waitFor();
  assert.equal(await formsOption.isChecked(), false);
  await formsOption.click();
  await page.getByText(/Open quiz to check Drive access/).waitFor();
  assert.equal(await formsOption.isChecked(), true);
  await capture('direct-forms');
  await go('/dashboard');
  const responses = page.getByRole('region', { name: '3 new quiz responses' });
  await responses.getByText(/Shared quiz · May include responses from other classes/).waitFor();
  assert.match(await grades.textContent(), /3 new quiz responses/);
  await responses.getByRole('link', { name: /Cells Quiz/ }).click();
  await page.getByText(/confirm access in Google Drive/).waitFor();
  failed = false;
  await press('Check again');
  await page.getByText(/confirm access in Google Drive/).waitFor({ state: 'hidden' });
  await page.getByText(/This shared quiz may include responses from other classes/).waitFor();
  await page.getByText(/You can grade matched responses now/).waitFor();
  await capture('shared-quiz');
  await page.setViewportSize({ width: 390, height: 844 });
  if (await panel.isVisible()) await press('Close Lulia');
  await capture('shared-quiz-phone');
  await press('Grade 2 new responses');
  await page.getByText('2 papers graded.', { exact: true }).waitFor();
  assert.deepEqual([...ungraded], ['unplaced']);
  await page.getByText(/You can grade matched responses now/).waitFor({ state: 'hidden' });
  await page.getByText(/Match unplaced responses to students below/).waitFor();
  await page.getByRole('combobox', { name: 'Student for Sam' }).selectOption('unplaced');
  await press('Grade as theirs');
  await page.getByText(/Graded as unplaced/).waitFor();
  assert.equal(ungraded.size, 0);
  await formsOption.click();
  await page.locator('#direct-form-alerts:enabled:not(:checked)').waitFor();
  assert.ok(enabled && !direct, 'Turning off direct checks keeps Classroom quiz alerts on');
  await press('Stop checking');
  await press('Check for 30 days');
  await press('Extend 30 days');
  await press('Turn off quiz alerts');
  await page.getByRole('button', { name: 'Turn on quiz alerts' }).waitFor();
  await go('/grades/classroom');
  await page.getByRole('button', { name: /Cell Structure Slides.*Checking hourly/ }).waitFor();
  assert.deepEqual(edits, ['agree', 'dismiss', 'grade-new', 'grade-typed', 'grade-edited', 'on', 'forms-on', 'forms-off', 'stop', 'start', 'extend', 'off']);
  await runDismissalSmoke({ page, science, math, go, cors, capture });
  await runGradebookSmoke({ page, science, go, cors });
  assert.deepEqual(errors, []);
  console.log('Classroom, automatic Slides and opt-in Forms checks passed on Today, Grades and Grade from Classroom, including mobile and class changes.');
} finally {
  await browser.close();
}
