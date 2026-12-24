import { rememberBrowserReturn, rememberReaderGuide } from './browserReturn.mjs';
import { activeSampleRegistration, recordNewTeacher, sampleRegistration } from './sampleEvents.mjs';

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

// The host-only session cookie never enters JavaScript. Every tab keeps its
// own in-memory binding. An old tab cannot use another account's new cookie.
const BINDING = 'X-Lulia-CSRF';
const ME = '/api/v1/auth/me';
const ROTATE = new Set(['/api/v1/auth/login', '/api/v1/auth/register',
  '/api/v1/auth/password/reset', '/api/v1/auth/password/change', '/api/v1/auth/google/exchange']);
export const SESSION_SIGNAL = 'lulia.session.changed';
// BroadcastChannel delivers messages to other channel objects in the
// sending document too. A per-document id avoids invalidating our own login.
export const SESSION_TAB = typeof window === 'undefined' ? '' : crypto.randomUUID();
let binding = null;
let epoch = 0;
let activeRequests = new AbortController();

export const hasSession = () => !!binding;
export const sessionEpoch = () => epoch;

export function clearAccountStorage({ preserveReturn = false, registering = false } = {}) {
  if (typeof window === 'undefined') return;
  try {
    // Clear credentials written by pre-migration clients. Never read them.
    for (const key of ['lulia.auth.token', 'admin_token', 'lulia_active_class_id']) {
      window.localStorage.removeItem(key);
    }
    // Keep device preferences, such as whether the reader is installed.
    for (const key of Object.keys(window.localStorage)) {
      if (/^lulia\.(?:create|ixl|hmh|curriculum)\./.test(key)) window.localStorage.removeItem(key);
    }
    for (const key of Object.keys(window.sessionStorage)) {
      if (preserveReturn && key === 'lulia.browser.signin') continue;
      if (registering && key === sampleRegistration && activeSampleRegistration(window.sessionStorage[key])) continue;
      if (key.startsWith('lulia.')) window.sessionStorage.removeItem(key);
    }
  } catch { /* private mode */ }
}

export function discardSession({ notify = false } = {}) {
  epoch++;
  binding = null;
  activeRequests.abort();
  activeRequests = new AbortController();
  clearAccountStorage();
  if (notify) announceChange();
}

function announceChange() {
  try { window.localStorage.setItem(SESSION_SIGNAL, crypto.randomUUID()); } catch {}
  if (typeof window !== 'undefined' && window.BroadcastChannel) {
    const channel = new BroadcastChannel(SESSION_SIGNAL);
    channel.postMessage(SESSION_TAB);
    channel.close();
  }
}

function changed() {
  return new DOMException('The signed-in account changed.', 'AbortError');
}

function requireSignIn(path, suspended) {
  discardSession();
  if (typeof window === 'undefined') return;
  if (path.startsWith('/api/v1/lulia/browser-')) rememberBrowserReturn('?browser=1');
  if (window.location.pathname === '/dashboard') rememberBrowserReturn(window.location.search);
  if (window.location.pathname === '/chrome-extension') rememberReaderGuide();
  document.body.hidden = true;
  window.location.replace('/login' + (suspended ? '?google=suspended' : ''));
}

/** Authenticated raw responses for file, HTML, multipart and JSON callers. */
export async function apiRequest(path, options = {}) {
  if (!path.startsWith('/api/v1/')) throw new Error('Expected a Lulia API path.');
  const started = epoch;
  const headers = new Headers(options.headers);
  headers.set('X-Lulia-Client', 'dashboard');
  if (binding) headers.set(BINDING, binding);
  const signal = options.signal
    ? AbortSignal.any([activeRequests.signal, options.signal]) : activeRequests.signal;
  const res = await fetch(API_BASE + path, {
    ...options, headers, signal, cache: 'no-store', credentials: 'include', redirect: 'error',
  });
  if (started !== epoch) throw changed();
  if (!res.ok) {
    const text = await res.text();
    if (started !== epoch) throw changed();
    const suspended = res.status === 403 && text.includes('account_suspended');
    if (binding && (suspended || (res.status === 403 && text.includes('session_mismatch')) ||
      (res.status === 401 && !path.startsWith('/api/v1/auth/') && !path.startsWith('/api/v1/admin/')))) {
      requireSignIn(path, suspended);
    }
    const error = new Error(`API ${res.status}: ${text}`);
    error.status = res.status;
    throw error;
  }
  return res;
}

export async function apiFetch(path, options = {}) {
  const started = epoch;
  const res = await apiRequest(path, {
    ...options, headers: { 'Content-Type': 'application/json', ...options.headers },
  });
  const result = res.status === 204 ? null : await res.json();
  if (started !== epoch) throw changed();
  if (path === ME || ROTATE.has(path)) {
    const next = res.headers.get(BINDING);
    if (!next) throw new Error('Could not verify the dashboard session.');
    if (ROTATE.has(path)) {
      // Preserve the current tab's return path through a successful login.
      epoch++;
      activeRequests.abort();
      activeRequests = new AbortController();
      const registering = path === '/api/v1/auth/register' || path === '/api/v1/auth/google/exchange';
      if (registering && result?.new_teacher === true) recordNewTeacher();
      if (path !== '/api/v1/auth/password/change') clearAccountStorage({ preserveReturn: true, registering });
      announceChange();
    } else if (binding && binding !== next) {
      requireSignIn(path, false);
      throw changed();
    }
    binding = next;
  }
  return result;
}

// pollAssignmentUntilDone — assignment generation is async: POST /assignments/
// generate returns { assignment_id, status:'generating' } immediately and the
// crew runs in the background. Poll GET /assignments/{id} until it finishes.
// Resolves with the full assignment object on 'complete'; throws on 'failed'
// or timeout. (Mirrors the Planner's pollProgress.)
// ---------------------------------------------------------------------------

export async function pollAssignmentUntilDone(assignmentId, { intervalMs = 3000, maxPolls = 140, onTick } = {}) {
  for (let i = 0; i < maxPolls; i++) {
    await new Promise(r => setTimeout(r, intervalMs));
    let data;
    try {
      data = await apiFetch(`/api/v1/assignments/${assignmentId}`);
    } catch {
      continue; // transient poll error — keep trying
    }
    onTick?.(data, i);
    if (data.status === 'complete') return data;
    if (data.status === 'failed') throw new Error(data.error || 'Generation failed.');
  }
  throw new Error("This is taking longer than usual. It may still finish: look in the class's Materials in a few minutes.");
}

export async function apiUpload(path, formData) {
  const started = epoch;
  const res = await apiRequest(path, { method: 'POST', body: formData });
  const data = await res.json();
  if (started !== epoch) throw changed();
  return data;
}
