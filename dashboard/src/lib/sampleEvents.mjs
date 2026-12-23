// First-party aggregate counts only. No account, class, free text, referrer
// or visitor identifier. A browser that blocks metrics can still use every sample.
export const sampleRegistration = 'lulia.sample.registration';
const tikTokArrival = 'lulia.sample.tiktok';
const seen = new Set();

function privateBrowsingRequested() {
  return typeof window === 'undefined' || navigator.globalPrivacyControl || navigator.doNotTrack === '1';
}

export function activeSampleRegistration(at) {
  const age = Date.now() - Number(at);
  return /^\d{13}$/.test(at) && age >= 0 && age < 30 * 60 * 1000;
}

export function logSample(action, lesson, format) {
  const event = [action, lesson, format].filter(Boolean).join('.');
  if (privateBrowsingRequested() || seen.has(event)) return;
  seen.add(event);
  fetch('/sample-events', {
    method: 'POST', credentials: 'omit', mode: 'same-origin', referrerPolicy: 'no-referrer',
    keepalive: true, headers: { 'X-Lulia-Sample': event },
  }).catch(() => {});
}

// Evaluate the source here. Never send the URL, referring page, query or time.
function fromTikTok() {
  const source = new URLSearchParams(window.location.search).get('utm_source');
  if (source !== null) return source.toLowerCase() === 'tiktok';
  if (!document.referrer) return false;
  const url = new URL(document.referrer);
  return url.protocol === 'https:' && (url.hostname === 'tiktok.com' || url.hostname.endsWith('.tiktok.com'));
}

export function recordLanding() {
  logSample('visit');
  if (privateBrowsingRequested()) return;
  try {
    const store = window.sessionStorage;
    // Reloading in this tab must not count or extend a second visit.
    if (activeSampleRegistration(store.getItem(tikTokArrival))) return;
    store.removeItem(tikTokArrival);
    if (!fromTikTok()) return;
    store.setItem(tikTokArrival, String(Date.now()));
    logSample('tiktok_visit');
  } catch { /* Invalid referrer or unavailable tab storage. */ }
}

// Only invoked for a verified new-account response, before session rotation
// clears the anonymous arrival. Login and onboarding alone never qualify.
export function recordNewTeacher() {
  try {
    const active = activeSampleRegistration(window.sessionStorage.getItem(tikTokArrival));
    window.sessionStorage.removeItem(tikTokArrival);
    if (active) logSample('tiktok_signup');
  } catch { /* Counting must never interrupt sign-in. */ }
}

export function startRegistration() {
  if (privateBrowsingRequested()) return;
  logSample('register_click');
  // This tab only. Expire a handoff if the teacher returns another day.
  try { sessionStorage.setItem(sampleRegistration, String(Date.now())); } catch { /* Storage is optional. */ }
}

export function registrationStep(step) {
  try {
    const active = activeSampleRegistration(sessionStorage.getItem(sampleRegistration));
    if (!active || step === 'onboarding') sessionStorage.removeItem(sampleRegistration);
    if (active) logSample(step);
  } catch { /* No storage, no attribution. */ }
}
