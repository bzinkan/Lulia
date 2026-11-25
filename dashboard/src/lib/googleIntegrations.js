import { apiFetch } from './api.js';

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

export function takeDraftReturn(result = 'connected') {
  try {
    const id = window.sessionStorage.getItem(DRAFT_RETURN_KEY);
    window.sessionStorage.removeItem(DRAFT_RETURN_KEY);
    if (result !== 'connected' && result !== 'missing_draft_permission') return null;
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

export function googleConnectionMessage(service, result) {
  switch (result) {
    case 'connected':
      return `${service.name} connected.`;
    case 'missing_permissions':
      return service.id === 'classroom'
        ? 'Google didn’t confirm both Classroom permissions. Review its list of services for access to your courses and to classwork and grades. If Google offers a choice, allow both and continue.'
        : 'Try Drive again and allow Lulia to use the Drive files you choose.';
    case 'missing_draft_permission':
      return 'Google didn’t grant permission to create Classroom drafts. Return to your material and allow Lulia to manage coursework when Google asks.';
    case 'offline_access_missing':
      return `Google didn’t return the access Lulia needs to keep ${service.name} connected. Please try connecting again.`;
    case 'denied':
      return `The ${service.name} permission request ended without approval. You can try again.`;
    case 'blocked':
      return `Your school’s Google Workspace may restrict ${service.name}. Ask your Google administrator to allow Lulia.`;
    case 'account_mismatch':
      return 'Choose your connected Classroom account to allow assignment drafts.';
    default:
      return `${service.name} could not finish connecting. Please try again.`;
  }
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
export function takeGoogleReturn(result) {
  try {
    window.sessionStorage.removeItem(RESUME_KEY);
    const saved = JSON.parse(window.sessionStorage.getItem(RETURN_KEY) || 'null');
    window.sessionStorage.removeItem(RETURN_KEY);
    if (!saved || typeof saved.path !== 'string' || !saved.path.startsWith('/') || saved.path.startsWith('//')) return null;
    if (Date.now() - Number(saved.at || 0) > RETURN_MINUTES * 60_000) return null;
    if (result === 'connected' && saved.resume) window.sessionStorage.setItem(RESUME_KEY, JSON.stringify(saved.resume));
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

const driveFolder = 'application/vnd.google-apps.folder';
const planningFileTypes = [
  'application/vnd.google-apps.document',
  'application/vnd.google-apps.spreadsheet',
  'text/csv',
  'application/pdf',
];

// The teacher may choose several items at once: files and whole folders
// ('any', the default), folders only ('folder'), or files inside a linked
// folder (a parentId). Outside a linked folder Google's chooser has two tabs:
// Drive (the teacher's own files and files shared with them) and Shared
// drives, which only shows when asked for. Lists, not thumbnails: with the
// drive.file permission Google shows Lulia no preview of a file not yet chosen.
export async function pickGoogleDriveItems(kind = 'any', parentId) {
  const [picker, config] = await Promise.all([
    loadPicker(),
    googleRequest('/drive/picker-token', { method: 'POST' }),
  ]);
  const insideFolder = Boolean(parentId);
  const folders = !insideFolder && kind !== 'file';
  const files = insideFolder || kind !== 'folder';
  const view = (sharedDrives) => {
    const docs = new picker.DocsView(picker.ViewId.DOCS);
    docs.setIncludeFolders(!insideFolder);
    docs.setSelectFolderEnabled(folders);
    docs.setMimeTypes([...(files ? planningFileTypes : []), ...(folders ? [driveFolder] : [])].join(','));
    if (picker.DocsViewMode) docs.setMode(picker.DocsViewMode.LIST);
    if (sharedDrives) docs.setEnableDrives(true);
    else if (insideFolder) docs.setParent(parentId);
    return docs;
  };
  const title = insideFolder ? 'Choose files in this folder'
    : !files ? 'Choose planning folders' : folders ? 'Choose planning files and folders' : 'Choose planning files';
  return new Promise((resolve, reject) => {
    const builder = new picker.PickerBuilder()
      .setTitle(title)
      .setAppId(config.app_id)
      .setDeveloperKey(config.developer_key)
      .setOAuthToken(config.access_token)
      .setOrigin(window.location.origin)
      .addView(view(false))
      .enableFeature(picker.Feature.MULTISELECT_ENABLED)
      .setCallback((event) => {
        const action = event[picker.Response.ACTION];
        if (action === picker.Action.CANCEL) resolve([]);
        if (action === 'error') reject(new Error('Google Picker could not open this selection. Please try again.'));
        if (action === picker.Action.PICKED) {
          const docs = event[picker.Response.DOCUMENTS] || [];
          resolve(docs.map(doc => doc[picker.Document.ID]).filter(Boolean));
        }
      });
    // setEnableDrives cannot be combined with setParent: inside a linked folder there is one tab.
    if (!insideFolder) builder.addView(view(true));
    builder.build().setVisible(true);
  });
}
