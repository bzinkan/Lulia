// Exercise the admin cost report with fictional billing records on a loopback dashboard.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const {chromium} = createRequire(import.meta.url)('playwright');
const origin = new URL(process.env.SMOKE_DASHBOARD_URL || 'http://localhost:3194');
const local = name => ['127.0.0.1','localhost','[::1]'].includes(name);
assert.ok(local(origin.hostname));
const browser = await chromium.launch({headless:true, executablePath:process.env.CHROME_BINARY || undefined});
try {
  const context = await browser.newContext();
  const completed = {task_id:'task',teacher_id:'teacher',kind:'make_video_worksheet',outcome:'completed',
    started_at:'2026-11-25T10:00:00Z',calls:5,credits_used:0,projected_credits:2,metered_usd:0.125,actual_usd:null};
  await context.addInitScript(() => {
    localStorage.setItem('admin_token','fictional-admin-session');
    localStorage.setItem('lulia.auth.token','fictional-teacher-session');
  });
  const matched = {usage_id:'00000000-0000-4000-a000-000000000001',billed_usd:'0.10',billing_reference:'fixture'};
  await context.route('**/*', async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (!local(url.hostname)) return route.abort();
    if (!url.pathname.startsWith('/api/v1/')) return route.continue();
    const headers = {'access-control-allow-origin':origin.origin,'access-control-allow-headers':'*',
      'access-control-allow-methods':'GET,POST,OPTIONS'};
    if (request.method() === 'OPTIONS') return route.fulfill({status:204,headers});
    let result = {};
    if (url.pathname.endsWith('/auth/me')) result = {teacher_id:'teacher',name:'Pilot owner',onboarding_complete:true};
    if (url.pathname.endsWith('/classes/')) result = {classes:[]};
    if (url.pathname.endsWith('/admin/costs')) result = {ai_cost_month:1,ai_calls_month:5,ai_cost_per_sheet:0.1,
      sheets_month:1,aws_monthly_estimate:0,top_teachers:[],by_model:[]};
    if (url.pathname.endsWith('/browser-pilot')) result = {rows:url.searchParams.has('calls') ? [matched] : [completed]};
    if (url.pathname.endsWith('/reconcile')) {
      assert.deepEqual(request.postDataJSON(),{calls:[matched]});
      completed.actual_usd = 0.1;
      result = {matched:1};
    }
    return route.fulfill({headers,json:result});
  });
  const page = await context.newPage();
  await page.goto(new URL('/admin/costs',origin).href);
  await page.getByLabel('Test a monthly credit allowance').fill('1');
  await page.getByText(/1 of 1 teachers would exceed/).waitFor();
  await page.getByText('Recent commands',{exact:true}).click();
  await page.getByRole('cell',{name:'completed',exact:true}).waitFor();
  const download = page.waitForEvent('download');
  await page.getByRole('button',{name:'Download tasks CSV'}).click();
  assert.match((await download).suggestedFilename(),/^browser-tasks-.*\.csv$/);
  await page.getByText('Match provider charges',{exact:true}).click();
  await page.getByLabel('Upload matched call charges').setInputFiles({name:'charges.json',mimeType:'application/json',
    buffer:Buffer.from(JSON.stringify([matched]))});
  await page.getByText('1 of 1 completed tasks have fully matched charges.',{exact:false}).waitFor();
  const recent = page.locator('details').filter({has:page.getByText('Recent commands',{exact:true})});
  if (!(await recent.evaluate(node => node.open))) await page.getByText('Recent commands',{exact:true}).click();
  await page.getByRole('cell',{name:'$0.1000',exact:true}).waitFor();
  console.log('Admin cost report, allowance simulation, task export and provider reconciliation passed.');
} finally {
  await browser.close();
}
