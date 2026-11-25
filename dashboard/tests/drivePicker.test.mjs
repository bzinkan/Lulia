import test from 'node:test';
import assert from 'node:assert/strict';
import * as integrations from '../src/lib/googleIntegrations.js';

const folderMime = 'application/vnd.google-apps.folder';
const fileMime = 'application/vnd.google-apps.document';

function installPicker(t, event) {
  const settings = { views: [], features: [] };
  class DocsView {
    constructor() { this.settings = {}; settings.views.push(this.settings); }
    setIncludeFolders(value) { this.settings.includeFolders = value; return this; }
    setSelectFolderEnabled(value) { this.settings.selectFolders = value; return this; }
    setMimeTypes(value) { this.settings.mimeTypes = value.split(','); return this; }
    setParent(value) { this.settings.parent = value; return this; }
    setEnableDrives(value) { this.settings.sharedDrives = value; return this; }
    setMode(value) { this.settings.mode = value; return this; }
  }
  class PickerBuilder {
    setDeveloperKey(value) { settings.developerKey = value; return this; }
    setAppId(value) { settings.appId = value; return this; }
    setOAuthToken(value) { settings.oauthToken = value; return this; }
    setOrigin() { return this; }
    setTitle() { return this; }
    enableFeature(value) { settings.features.push(value); return this; }
    addView(view) { settings.added = [...(settings.added || []), view.settings]; return this; }
    setCallback(callback) { this.callback = callback; return this; }
    build() { return { setVisible: () => this.callback(event) }; }
  }
  const previous = globalThis.window;
  globalThis.window = { location: { origin: 'https://example.org' }, google: { picker: {
    DocsView, PickerBuilder, ViewId: { DOCS: 'docs' }, Action: { PICKED: 'picked', CANCEL: 'cancel', ERROR: 'error' },
    Response: { ACTION: 'action', DOCUMENTS: 'docs' }, Document: { ID: 'id' },
    Feature: { MULTISELECT_ENABLED: 'multiselect' }, DocsViewMode: { LIST: 'list', GRID: 'grid' },
  } } };
  t.after(() => { if (previous) globalThis.window = previous; else delete globalThis.window; });
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.ok(url.endsWith('/api/v1/integrations/google/drive/picker-token'));
    assert.equal(options.method, 'POST');
    return Response.json({ app_id: '123', developer_key: 'browser-key', access_token: 'test-token' });
  });
  return settings;
}

test('one chooser selects files and whole folders, in a list, from Drive and shared drives', async t => {
  const settings = installPicker(t, { action: 'picked', docs: [{ id: 'planning-folder' }, { id: 'pacing-sheet' }] });
  assert.deepEqual(await integrations.pickGoogleDriveItems(), ['planning-folder', 'pacing-sheet']);
  assert.equal(settings.added.length, 2);
  for (const view of settings.added) {
    assert.equal(view.includeFolders, true);
    assert.equal(view.selectFolders, true);
    assert.ok(view.mimeTypes.includes(fileMime) && view.mimeTypes.includes(folderMime));
    assert.equal(view.mode, 'list');
  }
  assert.equal(settings.added[1].sharedDrives, true);
  assert.deepEqual(settings.features, ['multiselect']);
});

test('the file picker accepts supported documents, several at once, from Drive and shared drives', async t => {
  const settings = installPicker(t, { action: 'picked', docs: [{ id: 'lesson-doc' }, { id: 'pacing-sheet' }] });
  assert.deepEqual(await integrations.pickGoogleDriveItems('file'), ['lesson-doc', 'pacing-sheet']);
  const [drive, shared] = settings.added;
  assert.equal(settings.added.length, 2);
  for (const view of [drive, shared]) {
    assert.equal(view.includeFolders, true);
    assert.equal(view.selectFolders, false);
    assert.ok(view.mimeTypes.includes(fileMime));
    assert.equal(view.parent, undefined);
  }
  assert.equal(drive.sharedDrives, undefined);
  assert.equal(shared.sharedDrives, true);
  assert.deepEqual(settings.features, ['multiselect']);
  assert.equal(settings.appId, '123');
  assert.equal(settings.developerKey, 'browser-key');
  assert.equal(settings.oauthToken, 'test-token');
});

test('the folder picker selects folders in both tabs and cancellation leaves the selection empty', async t => {
  const settings = installPicker(t, { action: 'cancel' });
  assert.deepEqual(await integrations.pickGoogleDriveItems('folder'), []);
  assert.equal(settings.added.length, 2);
  for (const view of settings.added) {
    assert.equal(view.selectFolders, true);
    assert.deepEqual(view.mimeTypes, [folderMime]);
  }
  assert.deepEqual(settings.features, ['multiselect']);
});

test('choosing files inside a linked folder opens that folder in one tab and allows multiple grants', async t => {
  const settings = installPicker(t, { action: 'picked', docs: [{ id: 'one' }, { id: 'two' }] });
  assert.deepEqual(await integrations.pickGoogleDriveItems('file', 'folder-123'), ['one', 'two']);
  assert.equal(settings.added.length, 1);
  const [view] = settings.added;
  assert.equal(view.parent, 'folder-123');
  assert.equal(view.mode, 'list');
  assert.ok(!view.mimeTypes.includes(folderMime));
  assert.equal(view.sharedDrives, undefined);
  assert.equal(view.selectFolders, false);
  assert.deepEqual(settings.features, ['multiselect']);
});

test('a Google Picker error rejects instead of leaving the chooser busy', async t => {
  installPicker(t, { action: 'error' });
  await assert.rejects(integrations.pickGoogleDriveItems('file'), /Picker/);
});
