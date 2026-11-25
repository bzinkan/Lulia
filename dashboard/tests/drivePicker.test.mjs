import test from 'node:test';
import assert from 'node:assert/strict';
import * as integrations from '../src/lib/googleIntegrations.js';

const folderMime = 'application/vnd.google-apps.folder';
const fileMime = 'application/vnd.google-apps.document';

function installPicker(t, event) {
  const settings = {};
  class DocsView {
    setIncludeFolders(value) { settings.includeFolders = value; return this; }
    setSelectFolderEnabled(value) { settings.selectFolders = value; return this; }
    setMimeTypes(value) { settings.mimeTypes = value.split(','); return this; }
    setParent(value) { settings.parent = value; return this; }
  }
  class PickerBuilder {
    setDeveloperKey(value) { settings.developerKey = value; return this; }
    setAppId(value) { settings.appId = value; return this; }
    setOAuthToken(value) { settings.oauthToken = value; return this; }
    setOrigin() { return this; }
    setTitle() { return this; }
    enableFeature(value) { settings.feature = value; return this; }
    addView() { return this; }
    setCallback(callback) { this.callback = callback; return this; }
    build() { return { setVisible: () => this.callback(event) }; }
  }
  const previous = globalThis.window;
  globalThis.window = { location: { origin: 'https://example.org' }, google: { picker: {
    DocsView, PickerBuilder, ViewId: { DOCS: 'docs' }, Action: { PICKED: 'picked', CANCEL: 'cancel', ERROR: 'error' },
    Response: { ACTION: 'action', DOCUMENTS: 'docs' }, Document: { ID: 'id' },
    Feature: { MULTISELECT_ENABLED: 'multiselect' },
  } } };
  t.after(() => { if (previous) globalThis.window = previous; else delete globalThis.window; });
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.ok(url.endsWith('/api/v1/integrations/google/drive/picker-token'));
    assert.equal(options.method, 'POST');
    return Response.json({ app_id: '123', developer_key: 'browser-key', access_token: 'test-token' });
  });
  return settings;
}

test('the file picker accepts supported documents and lets the teacher browse folders', async t => {
  const settings = installPicker(t, { action: 'picked', docs: [{ id: 'lesson-doc' }] });
  assert.deepEqual(await integrations.pickGoogleDriveItems('file'), ['lesson-doc']);
  assert.equal(settings.includeFolders, true);
  assert.equal(settings.selectFolders, false);
  assert.ok(settings.mimeTypes.includes(fileMime));
  assert.equal(settings.appId, '123');
  assert.equal(settings.developerKey, 'browser-key');
  assert.equal(settings.oauthToken, 'test-token');
});

test('the folder picker selects folders and cancellation leaves the selection empty', async t => {
  const settings = installPicker(t, { action: 'cancel' });
  assert.deepEqual(await integrations.pickGoogleDriveItems('folder'), []);
  assert.equal(settings.selectFolders, true);
  assert.deepEqual(settings.mimeTypes, [folderMime]);
});

test('choosing files inside a linked folder opens that folder and allows multiple grants', async t => {
  const settings = installPicker(t, { action: 'picked', docs: [{ id: 'one' }, { id: 'two' }] });
  assert.deepEqual(await integrations.pickGoogleDriveItems('file', 'folder-123'), ['one', 'two']);
  assert.equal(settings.parent, 'folder-123');
  assert.equal(settings.feature, 'multiselect');
  assert.equal(settings.selectFolders, false);
});

test('a Google Picker error rejects instead of leaving the chooser busy', async t => {
  installPicker(t, { action: 'error' });
  await assert.rejects(integrations.pickGoogleDriveItems('file'), /Picker/);
});
