import { hostProvider, luliaOrigin, normalizedHost } from './handoff.mjs';
import { blockedSchoolURL } from './schoolSafety.mjs';

export const PORT_NAME = 'lulia.browser.v1';
const LOCAL = new Set(['localhost', '127.0.0.1']);
const IXL = /(?:^|\.)ixl\.(?:com|ca|co\.uk|com\.au|co\.nz|ie)$/i;

export function attachmentFor(value, development = false) {
  let url;
  try { url = new URL(value); } catch { return null; }
  if (blockedSchoolURL(value)) return null;
  const host = normalizedHost(url.hostname);
  const local = LOCAL.has(host);
  const fixture = development && (local || url.protocol === 'file:') && hostProvider(value, true);
  if (fixture) return { mode: 'fixture', origin: url.origin, host: url.hostname || 'local file', provider: fixture };
  if (url.username || url.password || (url.protocol !== 'https:' && !(development && local && url.protocol === 'http:'))) return null;
  if (luliaOrigin(url.origin, development) && !(development && local)) return null;
  if (url.origin === 'https://nextgensms.optionc.com') {
    if (/\/(?:login|logout|auth|account|admin|term[-_]?grades?|report[-_]?cards?)(?:[/.]|$)/i.test(url.pathname)) return null;
    return {mode:'optionc', origin:url.origin, host, provider:'optionc'};
  }
  if (host === 'optionc.com' || host.endsWith('.optionc.com'))
    return {mode:'guidance', origin:url.origin, host, provider:'optionc-help'};
  if (host === 'classdojo.com' || host.endsWith('.classdojo.com')) {
    return {mode:'handoff', origin:url.origin, host, provider:'classdojo'};
  }
  if (/(?:^|\.)(?:youtube\.com|youtube-nocookie\.com)$/.test(host) || host === 'youtu.be') {
    return {mode:'video', origin:url.origin, host, provider:'youtube'};
  }
  const provider = hostProvider(value) || (IXL.test(host) ? 'ixl' : null);
  if (!['ixl','quill'].includes(provider) && /\/(?:login|logout|account|user|participants?|gradebook|grades?|submissions?)(?:[/.]|$)/i.test(url.pathname)) return null;
  return { mode: provider === 'ixl' || provider === 'quill' ? 'export' : 'resource', origin: url.origin, host, provider };
}

export function destinationKey({ origin, tabId, teacherId, classId }) {
  return JSON.stringify([origin, tabId, String(teacherId), String(classId)]);
}

export function capabilityForPanel(attachment, capabilities, armed=false) {
  if (!attachment) return '';
  if (attachment.provider === 'optionc-help') return 'Attach the OptionC NextGen teacher gradebook to review assignment grades.';
  if (attachment.provider === 'optionc') return 'Ask Lulia to enter approved assignment grades. Review the matches and changes before anything is entered in OptionC.';
  if (attachment.provider === 'classdojo') return 'Lulia prepares a list from approved work in this class. You award the points in ClassDojo.';
  if (attachment.mode==='fixture') return 'Open this fictional report to review it in the selected class.';
  if (attachment.mode==='video') return 'Preview a video for your class grade. Find another or use it for a gradable worksheet or slides with questions.';
  if (attachment.mode==='export') return attachment.provider==='quill'
    ? 'Lulia can plan from your Quill diagnostic or export and open the assignment page. You choose the students and assign the pack in Quill.'
    : 'Lulia can build a growth plan from your IXL export or reviewed diagnostic. You suggest the skill to the student in IXL.';
  if (attachment.mode!=='resource') return '';
  if (!capabilities) return (armed ? 'Lulia checks each new page for teaching controls before acting.' :
    'Choose Work on this tab to check its teaching controls.')+' You review passages before sharing and confirm changes before submission.';
  if (!capabilities.read) return 'Use this teaching site directly. Its policy limits Lulia’s access.';
  const actions=['review a passage',...(capabilities.search ? ['search this page'] : []),...(capabilities.browse ? ['follow teaching links or page controls'] : [])];
  const reading=actions.length===1 ? actions[0] : actions.slice(0,-1).join(', ')+' and '+actions.at(-1);
  return 'Lulia can '+reading+'. '+(capabilities.change
    ? 'It can prepare a change here. You review the details and confirm submission.'
    : !capabilities.write ? 'You make changes directly on this site.' : 'You review what goes back to your class.');
}

export function teacherPage(sender, development = false) {
  if (sender?.frameId !== 0 || !Number.isInteger(sender.tab?.id) || !luliaOrigin(sender.origin, development)) return false;
  let page;
  try { page = new URL(sender.url); } catch { return false; }
  const publicOrStudent = /^\/(?:$|(?:auth|login|onboarding|join|play|privacy|terms|forgot-password|reset-password|_next)(?:\/|$))/;
  return page.origin === sender.origin && !publicOrStudent.test(page.pathname);
}

const validId = id => typeof id === 'string' && /^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(id);
const clipped = (value, limit) => typeof value === 'string' ? value.trim().slice(0, limit) : '';

export function snapshotForPanel(value = {}) {
  const messages = Array.isArray(value.messages) ? value.messages.slice(-24).flatMap((m) =>
    ['user', 'assistant'].includes(m?.role) && typeof m.text === 'string' ? [{role:m.role, text:clipped(m.text, 4000)}] : []) : [];
  const threadId = value.worksheetThreadId;
  const snapshot = {taskId:clipped(value.taskId, 80), messages, status:clipped(value.status, 300),
    ...(value.videoReviewPending === true && {videoReviewPending:true})};
  if (typeof value.phase==='string' && /^[a-z_]{1,40}$/.test(value.phase)) snapshot.phase=value.phase;
  if (validId(threadId)) {
    snapshot.worksheetThreadId = threadId;
    if (['pending','delayed','ready','failed'].includes(value.worksheetState)) snapshot.worksheetState = value.worksheetState;
    if (snapshot.worksheetState === 'ready' && validId(value.worksheetAssignmentId))
      snapshot.worksheetAssignmentId = value.worksheetAssignmentId;
  }
  if (validId(value.growthReportId)) snapshot.growthReportId = value.growthReportId;
  if (validId(value.quillReportId)) snapshot.quillReportId = value.quillReportId;
  if (snapshot.taskId && validId(value.siteResultId)) snapshot.siteResultId=value.siteResultId;
  if (snapshot.taskId && Array.isArray(value.siteActivity))
    snapshot.siteActivity=value.siteActivity.slice(-12).map(item=>clipped(item,140)).filter(Boolean);
  if (typeof value.classGrowthAvailable === 'boolean') snapshot.classGrowthAvailable = value.classGrowthAvailable;
  if (value.working === true && snapshot.taskId && !snapshot.videoReviewPending) snapshot.working = true;
  if (!snapshot.videoReviewPending && (snapshot.worksheetThreadId || (!threadId && snapshot.taskId))) {
    const title = clipped(value.worksheetVideo?.title, 200);
    const url = value.worksheetVideo?.url;
    const id = typeof url === 'string' && /^https:\/\/www\.youtube\.com\/watch\?v=([\w-]{11})$/.exec(url)?.[1];
    if (title && id) {
      snapshot.worksheetVideo = {title, url:'https://www.youtube.com/watch?v=' + id};
      for (const key of ['creator','gradeFit']) {
        const detail=clipped(value.worksheetVideo[key],160);
        if (detail) snapshot.worksheetVideo[key]=detail;
      }
      if (snapshot.taskId && value.videoFound === true) snapshot.videoFound = true;
      if (snapshot.taskId && validId(value.videoSlidesId)) snapshot.videoSlidesId = value.videoSlidesId;
      if (snapshot.taskId && value.retryVideoMaterial === true && !snapshot.working &&
          !snapshot.worksheetThreadId && !snapshot.videoSlidesId) snapshot.retryVideoMaterial = true;
      if (value.videoChoicePending === true && !snapshot.working && !snapshot.worksheetThreadId && !snapshot.videoSlidesId)
        snapshot.videoChoicePending = true;
      if (!snapshot.videoChoicePending && snapshot.taskId && value.canCreateVideoSlides === true && !snapshot.working && !snapshot.videoSlidesId)
        snapshot.canCreateVideoSlides = true;
    }
  }
  return snapshot;
}

export function safeResource(value, origin) {
  if (value?.reviewed !== true || !origin || value.host !== normalizedHost(new URL(origin).hostname)) return null;
  const title = clipped(value.title, 160);
  const excerpt = clipped(value.excerpt, 1600);
  const directIdentifier = /[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b(?:student|learner)\s*(?:name\s*:|:\s*\S|(?:id|number|#)\s*[:#]?\s*(?=[\w-]*\d)[\w-]+)|\b\d{3}-\d{2}-\d{4}\b/i;
  if (!title || !excerpt || directIdentifier.test(title + ' ' + excerpt)) return null;
  return {title, excerpt, host:value.host};
}
