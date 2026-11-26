// Exercise the injected OptionC reader on local route fixtures in a fresh browser.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {optioncPage} from '../optioncPage.mjs';

const {chromium}=createRequire(import.meta.url)('playwright');
const origin='https://nextgensms.optionc.com';
const browser=await chromium.launch({executablePath:process.env.CHROME_BINARY || undefined,
  args:['--disable-background-networking','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND']});
try {
  const page=await browser.newPage();
  const paths=[], pageErrors=[];
  page.on('pageerror',error=>pageErrors.push(error.message));
  const dashboard=`<nav>
    <a id="tools" href="/teacher-tools">Teacher Tools</a>
    <a href="/courses/join">Courses</a><a href="/gradebook/delete">Grade Management</a>
    <a href="/course?next=https://elsewhere.invalid/">Course</a>
    <a href="/course?student=Fictional">Course Tools</a><a href="/files/course.pdf">My Course</a>
    <a href="/course-info">Fictional Learner</a><a href="/class" aria-label="My Class">Learner Name</a>
    <a href="/faculty">Faculty</a><a href="/academic">Faculty</a>
    <a href="/school">School</a><a href="/school">School Home</a>
    <a href="/workspace" download>Workspace</a><a href="/staff" onclick="window.fixtureClicked=true">Staff</a>
    <a href="/courses" target="_blank">Course List</a><a href="https://elsewhere.invalid/courses">My Courses</a>
    <a href="http://[">Teacher Dashboard</a><a href="javascript:void(0)">Classroom</a><a href="/assignments" role="button">Assignments</a>
    <a href="/grading" hidden>Grading</a>
    <form><a href="/resources">Resources</a></form><table><tr><td><a href="/overview">Overview</a></td></tr></table>
  </nav><main><a href="/dashboard/home">Home</a></main>`;
  const pages=new Map([['/dashboard',dashboard],['/teacher-tools','<div role="navigation"><a href="/academic/workspace">Academic Workspace</a></div>'],
    ['/academic/workspace','<nav><a href="/courses">Courses</a></nav>'],['/courses','<main>Fictional course catalog</main>']]);
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());
    if(url.origin!==origin || !pages.has(url.pathname) || route.request().method()!=='GET') return route.abort();
    paths.push(url.pathname);
    return route.fulfill({contentType:'text/html',body:pages.get(url.pathname)});
  });
  await page.goto(origin+'/dashboard');
  // The page function must serialize without capturing any extension variables.
  const call=(op,kind)=>page.evaluate(({code,origin,op,kind})=>Function('return ('+code+')')()(origin,op,{kind}),
    {code:optioncPage.toString(),origin,op,kind});
  const first=await call('observe');
  assert.equal(first.navigationLinks.length,1);assert.equal(first.navigationLinks[0].label,'teacher tools');
  assert.match(first.navigationLinks[0].kind,/^link_[a-f0-9]{16}$/);
  assert.deepEqual(first.navigationLinks,(await call('observe')).navigationLinks);
  const stale=first.navigationLinks[0].kind;
  await page.locator('#tools').evaluate(a=>a.href='/teacher/center');
  assert.match((await call('navigate',stale)).error,/chang|avail/i);
  assert.equal(new URL(page.url()).pathname,'/dashboard');
  await page.locator('#tools').evaluate(a=>{a.href='/teacher-tools';a.addEventListener('click',()=>{throw Error('Unexpected click handler');});});
  for(const [label,path] of [['teacher tools','/teacher-tools'],['academic workspace','/academic/workspace'],['courses','/courses']]) {
    const {navigationLinks}=await call('observe');
    assert.deepEqual(navigationLinks.map(item=>item.label),[label]);
    await Promise.all([page.waitForURL(origin+path),call('navigate',navigationLinks[0].kind)]);
  }
  assert.deepEqual(paths,['/dashboard','/teacher-tools','/academic/workspace','/courses']);
  assert.deepEqual(pageErrors,[]);
  console.log('Verified three private, read-only navigation hops, blocked ambiguous and unsafe links, and rejected a stale choice.');
} finally {await browser.close();}
