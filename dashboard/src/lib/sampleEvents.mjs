// First-party aggregate counts only. No account, class, free text, referrer
// or visitor identifier. A browser that blocks metrics can still use every sample.
export const sampleRegistration = 'lulia.sample.registration';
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
