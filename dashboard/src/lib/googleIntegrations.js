import { apiFetch } from './api';

export const GOOGLE_INTEGRATIONS = '/api/v1/integrations/google';

export function googleRequest(path = '', options) {
  return apiFetch(GOOGLE_INTEGRATIONS + path, options);
}

export function googleJson(path, method, value) {
  return googleRequest(path, { method, body: JSON.stringify(value) });
}

const DRAFT_RETURN_KEY = 'lulia.classroom.draft-return';

export function persistDraftReturn(assignmentId) {
  try { window.sessionStorage.setItem(DRAFT_RETURN_KEY, assignmentId); } catch {}
}

export function takeDraftReturn() {
  try {
    const id = window.sessionStorage.getItem(DRAFT_RETURN_KEY);
    window.sessionStorage.removeItem(DRAFT_RETURN_KEY);
    return /^[0-9a-f-]{36}$/i.test(id ?? '') ? id : null;
  } catch {
    return null;
  }
}

export async function startGoogleConnection(provider, write = false, beforeNavigation) {
  const result = await googleJson('/' + provider + '/connect', 'POST', { write });
  beforeNavigation?.();
  window.location.assign(result.authorization_url);
}

// Connect where the teacher is: Google's permission page, then straight back to
// this page (Settings forwards the return), where `resume` finishes what was asked.
const RETURN_KEY = 'lulia.google.return';
const RESUME_KEY = 'lulia.google.resume';
const RETURN_MINUTES = 15;

export function connectAndReturn(provider, { write = false, resume = null } = {}) {
  return startGoogleConnection(provider, write, () => {
    try {
      window.sessionStorage.setItem(RETURN_KEY, JSON.stringify({
        path: window.location.pathname + window.location.search, resume, at: Date.now(),
      }));
    } catch {}
  });
}

/** On the page Google sent the teacher back to: where to go next, or null. */
export function takeGoogleReturn() {
  try {
    const saved = JSON.parse(window.sessionStorage.getItem(RETURN_KEY) || 'null');
    window.sessionStorage.removeItem(RETURN_KEY);
    if (!saved || typeof saved.path !== 'string' || !saved.path.startsWith('/') || saved.path.startsWith('//')) return null;
    if (Date.now() - Number(saved.at || 0) > RETURN_MINUTES * 60_000) return null;
    if (saved.resume) window.sessionStorage.setItem(RESUME_KEY, JSON.stringify(saved.resume));
    return saved.path;
  } catch {
    return null;
  }
}

/** The step to finish after coming back, when `matches` says it belongs to this button. */
export function takeResume(matches) {
  try {
    const resume = JSON.parse(window.sessionStorage.getItem(RESUME_KEY) || 'null');
    if (!resume || !matches(resume)) return null;
    window.sessionStorage.removeItem(RESUME_KEY);
    return resume;
  } catch {
    return null;
  }
}

// One status read per page load: which Google connections the server offers and
// whether this teacher has them. Buttons hide themselves when Google is switched off.
let providersLoad;

export function loadGoogleProviders() {
  if (!providersLoad) {
    providersLoad = googleRequest('').then((r) => r?.providers || {}).catch(() => ({}));
  }
  return providersLoad;
}

export function forgetGoogleProviders() {
  providersLoad = undefined;
}

let pickerLoad;

function loadPicker() {
  if (window.google?.picker) return Promise.resolve(window.google.picker);
  if (!pickerLoad) {
    pickerLoad = new Promise((resolve, reject) => {
      const failed = () => reject(new Error('Google Picker did not load.'));
      const initialize = () => window.gapi.load('picker', {
        callback: () => resolve(window.google.picker),
        onerror: failed,
        timeout: 10_000,
        ontimeout: failed,
      });
      if (window.gapi?.load) {
        initialize();
        return;
      }
      const script = document.createElement('script');
      script.src = 'https://apis.google.com/js/api.js';
      script.async = true;
      script.onerror = () => {
        script.remove();
        failed();
      };
      script.onload = initialize;
      document.head.appendChild(script);
    }).catch((error) => {
      pickerLoad = undefined;
      throw error;
    });
  }
  return pickerLoad;
}

export async function pickGoogleDriveFile() {
  const [picker, config] = await Promise.all([
    loadPicker(),
    googleRequest('/drive/picker-token', { method: 'POST' }),
  ]);
  const view = new picker.DocsView(picker.ViewId.DOCS);
  view.setMimeTypes([
    'application/vnd.google-apps.document',
    'application/vnd.google-apps.spreadsheet',
    'text/csv',
    'application/pdf',
  ].join(','));
  return new Promise((resolve) => {
    new picker.PickerBuilder()
      .setAppId(config.app_id)
      .setDeveloperKey(config.developer_key)
      .setOAuthToken(config.access_token)
      .setOrigin(window.location.origin)
      .addView(view)
      .setCallback((event) => {
        const action = event[picker.Response.ACTION];
        if (action === picker.Action.CANCEL) resolve(null);
        if (action === picker.Action.PICKED) {
          resolve(event[picker.Response.DOCUMENTS]?.[0]?.[picker.Document.ID] ?? null);
        }
      })
      .build()
      .setVisible(true);
  });
}
