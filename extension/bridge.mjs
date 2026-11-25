import { hostProvider, luliaOrigin, normalizedHost } from './handoff.mjs';

export const PORT_NAME = 'lulia.browser.v1';
const LOCAL = new Set(['localhost', '127.0.0.1']);
const IXL = /(?:^|\.)ixl\.(?:com|ca|co\.uk|com\.au|co\.nz|ie)$/i;

export function attachmentFor(value, development = false) {
  let url;
  try { url = new URL(value); } catch { return null; }
  const host = normalizedHost(url.hostname);
  const local = LOCAL.has(host);
  const fixture = development && (local || url.protocol === 'file:') && hostProvider(value, true);
  if (fixture) return { mode: 'fixture', origin: url.origin, host: url.hostname || 'local file', provider: fixture };
  if (url.username || url.password || (url.protocol !== 'https:' && !(development && local && url.protocol === 'http:'))) return null;
  if (luliaOrigin(url.origin, development) && !(development && local)) return null;
  const provider = hostProvider(value) || (IXL.test(host) ? 'ixl' : null);
  if (!['ixl','quill'].includes(provider) && /\/(?:login|logout|account|user|participants?|gradebook|grades?|submissions?)(?:[/.]|$)/i.test(url.pathname)) return null;
  return { mode: provider === 'ixl' || provider === 'quill' ? 'export' : 'resource', origin: url.origin, host, provider };
}

export function destinationKey({ origin, tabId, teacherId, classId }) {
  return JSON.stringify([origin, tabId, String(teacherId), String(classId)]);
}

export function teacherPage(sender, development = false) {
  if (sender?.frameId !== 0 || !Number.isInteger(sender.tab?.id) || !luliaOrigin(sender.origin, development)) return false;
  let page;
  try { page = new URL(sender.url); } catch { return false; }
  const publicOrStudent = /^\/(?:$|(?:auth|login|onboarding|join|play|privacy|terms|forgot-password|reset-password|_next)(?:\/|$))/;
  return page.origin === sender.origin && !publicOrStudent.test(page.pathname);
}

const clipped = (value, limit) => typeof value === 'string' ? value.trim().slice(0, limit) : '';

export function snapshotForPanel(value = {}) {
  const messages = Array.isArray(value.messages) ? value.messages.slice(-24).flatMap((m) =>
    ['user', 'assistant'].includes(m?.role) && typeof m.text === 'string' ? [{role:m.role, text:clipped(m.text, 4000)}] : []) : [];
  return {taskId:clipped(value.taskId, 80), messages, status:clipped(value.status, 300)};
}

export function safeResource(value, origin) {
  if (value?.reviewed !== true || !origin || value.host !== normalizedHost(new URL(origin).hostname)) return null;
  const title = clipped(value.title, 160);
  const excerpt = clipped(value.excerpt, 1600);
  const directIdentifier = /[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b(?:student|learner)\s*(?:name\s*:|:\s*\S|(?:id|number|#)\s*[:#]?\s*(?=[\w-]*\d)[\w-]+)|\b\d{3}-\d{2}-\d{4}\b/i;
  if (!title || !excerpt || directIdentifier.test(title + ' ' + excerpt)) return null;
  return {title, excerpt, host:value.host};
}
