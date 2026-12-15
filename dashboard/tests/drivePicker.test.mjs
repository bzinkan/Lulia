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
    setFileIds(value) { this.settings.fileIds = value; return this; }
  }
  class PickerBuilder {
    setDeveloperKey(value) { settings.developerKey = value; return this; }
    setAppId(value) { settings.appId = value; return this; }
    setOAuthToken(value) { settings.oauthToken = value; return this; }
    setOrigin() { return this; }
    setTitle(value) { settings.title = value; return this; }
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


test('the chooser takes files only, several at once, in a list, from Drive and shared drives', async t => {
  const settings = installPicker(t, { action: 'picked', docs: [{ id: 'lesson-doc' }, { id: 'pacing-sheet' }] });
  assert.deepEqual(await integrations.pickGoogleDriveItems(), ['lesson-doc', 'pacing-sheet']);
  const [drive, shared] = settings.added;
  assert.equal(settings.added.length, 2);
  for (const view of [drive, shared]) {
    // Folders are there to open, never to choose: choosing one would give Lulia the folder alone.
    assert.equal(view.includeFolders, true);
    assert.equal(view.selectFolders, false);
    assert.ok(view.mimeTypes.includes(fileMime));
    // Word and Excel files uploaded to Drive, beside Google's own formats (Phase 122).
    for (const kind of ['wordprocessingml.document', 'spreadsheetml.sheet']) {
      assert.ok(view.mimeTypes.includes(`application/vnd.openxmlformats-officedocument.${kind}`));
    }
    assert.ok(!view.mimeTypes.includes(folderMime));
    assert.equal(view.mode, 'list');
    assert.equal(view.parent, undefined);
  }
  assert.equal(drive.sharedDrives, undefined);
  assert.equal(shared.sharedDrives, true);
  assert.deepEqual(settings.features, ['multiselect']);
  assert.equal(settings.title, 'Choose planning files');
  assert.equal(settings.appId, '123');
  assert.equal(settings.developerKey, 'browser-key');
  assert.equal(settings.oauthToken, 'test-token');
});

test('cancelling the chooser leaves the selection empty', async t => {
  installPicker(t, { action: 'cancel' });
  assert.deepEqual(await integrations.pickGoogleDriveItems(), []);
});

test('a folder linked earlier opens for its files, in one tab, under a heading that names it', async t => {
  const settings = installPicker(t, { action: 'picked', docs: [{ id: 'one' }, { id: 'two' }, { id: 'three' }] });
  const ids = await integrations.pickGoogleDriveItems('folder-123', 'Select the files in Unit 3 for Lulia');
  assert.deepEqual(ids, ['one', 'two', 'three']);
  assert.equal(settings.added.length, 1);
  const [view] = settings.added;
  assert.equal(view.parent, 'folder-123');
  assert.equal(view.includeFolders, false);
  assert.equal(view.selectFolders, false);
  assert.equal(view.sharedDrives, undefined);
  assert.equal(view.mode, 'list');
  assert.equal(settings.title, 'Select the files in Unit 3 for Lulia');
  assert.deepEqual(settings.features, ['multiselect']);
});

test('turned-in copies open by themselves, so the teacher selects exactly those', async t => {
  const settings = installPicker(t, { action: 'picked', docs: [{ id: 'copy-1' }, { id: 'copy-2' }] });
  const ids = await integrations.pickGoogleFiles(['copy-1', 'copy-2'], 'Select every copy');
  assert.deepEqual(ids, ['copy-1', 'copy-2']);
  assert.equal(settings.added.length, 1);
  const [view] = settings.added;
  assert.equal(view.fileIds, 'copy-1,copy-2');
  // Google does not allow these beside a list of files.
  assert.equal(view.parent, undefined);
  assert.equal(view.sharedDrives, undefined);
  assert.equal(view.mode, 'list');
  assert.equal(settings.title, 'Select every copy');
  assert.deepEqual(settings.features, ['multiselect']);
});

test('with nothing to choose, Google is not opened', async t => {
  const settings = installPicker(t, { action: 'cancel' });
  assert.deepEqual(await integrations.pickGoogleFiles([], 'Select every copy'), []);
  assert.equal(settings.views.length, 0);
});

test('a Google Picker error rejects instead of leaving the chooser busy', async t => {
  installPicker(t, { action: 'error' });
  await assert.rejects(integrations.pickGoogleDriveItems(), /Picker/);
});

test('a Form is chosen from the teacher’s Forms, or alone when Lulia knows which file it is', async t => {
  const settings = installPicker(t, { action: 'picked', docs: [{ id: 'form-1' }] });
  assert.deepEqual(await integrations.pickGoogleForms('Select “Cells quiz”, then press Select'), ['form-1']);
  assert.equal(settings.added.length, 2);                       // My Drive and Shared drives
  for (const view of settings.added) assert.equal(String(view.mimeTypes), 'application/vnd.google-apps.form');
  assert.equal(settings.added[1].sharedDrives, true);
  assert.equal(settings.title, 'Select “Cells quiz”, then press Select');

  const one = installPicker(t, { action: 'picked', docs: [{ id: 'form-2' }] });
  await integrations.pickGoogleForms('Select the Form', ['form-2']);
  assert.equal(one.added.length, 1);
  assert.equal(one.added[0].fileIds, 'form-2');
  assert.equal(one.added[0].sharedDrives, undefined);
});
