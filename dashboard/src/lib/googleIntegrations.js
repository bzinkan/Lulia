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

export async function startGoogleConnection(provider, write = false, beforeNavigation, roster = false) {
  const result = await googleJson('/' + provider + '/connect', 'POST', { write, roster });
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
    case 'missing_roster_permission':
      return 'Google didn’t grant permission to see your class lists. Try Copy class lists again and allow Lulia to see your classes’ students.';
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

export function connectAndReturn(provider, { write = false, roster = false, resume = null, returnPath } = {}) {
  return startGoogleConnection(provider, write, () => {
    try {
      window.sessionStorage.setItem(RETURN_KEY, JSON.stringify({
        path: returnPath ?? (window.location.pathname + window.location.search), resume, at: Date.now(),
      }));
    } catch {}
  }, roster);
}

/** Copy each linked Classroom course's students into its Lulia class list (one class, or all). */
export function copyClassLists(classId) {
  return googleJson('/classroom/class-lists', 'POST', classId ? { class_id: classId } : {});
}

/** One line for what a copy did, per class. */
export function classListSummary(classes = []) {
  return classes.map((item) => {
    const parts = [];
    if (item.added) parts.push(`${item.added} added`);
    if (item.returned) parts.push(`${item.returned} back on the list`);
    if (item.already) parts.push(`${item.already} already there`);
    if (item.skipped) parts.push(`${item.skipped} did not fit (99 numbers at most)`);
    return `${item.class_name}: ${parts.join(', ') || 'no students in the linked course'}.`;
  }).join(' ');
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

const planningFileTypes = [
  'application/vnd.google-apps.document',
  'application/vnd.google-apps.spreadsheet',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  'text/csv',
  'application/pdf',
];

// The teacher chooses files, several at once. Google lets Lulia read only the
// files a teacher selects (choosing a folder would select the folder alone), so
// folders are for opening, not choosing. Outside a linked folder the chooser has
// two tabs: Drive (the teacher's own files and files shared with them) and
// Shared drives, which only shows when asked for. Lists, not thumbnails: with
// the drive.file permission Google shows Lulia no preview of an unchosen file.
// A parentId opens a folder linked before Phase 72, to add files from it.
export async function pickGoogleDriveItems(parentId, heading) {
  const [picker, config] = await Promise.all([
    loadPicker(),
    googleRequest('/drive/picker-token', { method: 'POST' }),
  ]);
  const insideFolder = Boolean(parentId);
  const view = (sharedDrives) => {
    const docs = new picker.DocsView(picker.ViewId.DOCS);
    docs.setIncludeFolders(!insideFolder);
    docs.setSelectFolderEnabled(false);
    docs.setMimeTypes(planningFileTypes.join(','));
    if (picker.DocsViewMode) docs.setMode(picker.DocsViewMode.LIST);
    if (sharedDrives) docs.setEnableDrives(true);
    else if (insideFolder) docs.setParent(parentId);
    return docs;
  };
  const title = heading || (insideFolder ? 'Select the files in this folder' : 'Choose planning files');
  // setEnableDrives cannot be combined with setParent: inside a linked folder there is one tab.
  return openPicker(picker, config, title, insideFolder ? [view(false)] : [view(false), view(true)]);
}

// Exactly these files, for the teacher to select (Phase 126): with drive.file Google lets Lulia open
// a student's copy only after the teacher chooses it. A file the teacher cannot see is left out.
export async function pickGoogleFiles(fileIds, heading) {
  if (!fileIds?.length) return [];
  const [picker, config] = await Promise.all([
    loadPicker(),
    googleRequest('/drive/picker-token', { method: 'POST' }),
  ]);
  const docs = new picker.DocsView(picker.ViewId.DOCS);
  docs.setFileIds(fileIds.join(','));
  if (picker.DocsViewMode) docs.setMode(picker.DocsViewMode.LIST);
  return openPicker(picker, config, heading, [docs]);
}

// The teacher's own Google Forms, to choose a quiz from (Phase 205). Classroom often gives only the link students open,
// which does not say which file in Drive the Form is; when it does say, the chooser opens on just that one.
export async function pickGoogleForms(heading, fileIds = []) {
  const [picker, config] = await Promise.all([
    loadPicker(),
    googleRequest('/drive/picker-token', { method: 'POST' }),
  ]);
  const view = (sharedDrives) => {
    const docs = new picker.DocsView(picker.ViewId.DOCS);
    if (fileIds.length) docs.setFileIds(fileIds.join(','));
    else docs.setMimeTypes('application/vnd.google-apps.form');
    if (picker.DocsViewMode) docs.setMode(picker.DocsViewMode.LIST);
    if (sharedDrives) docs.setEnableDrives(true);
    return docs;
  };
  return openPicker(picker, config, heading, fileIds.length ? [view(false)] : [view(false), view(true)]);
}

function openPicker(picker, config, title, views) {
  return new Promise((resolve, reject) => {
    const builder = new picker.PickerBuilder()
      .setTitle(title)
      .setAppId(config.app_id)
      .setDeveloperKey(config.developer_key)
      .setOAuthToken(config.access_token)
      .setOrigin(window.location.origin)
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
    for (const view of views) builder.addView(view);
    builder.build().setVisible(true);
  });
}
