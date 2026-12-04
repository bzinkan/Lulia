import test from 'node:test';
import assert from 'node:assert/strict';
import { apiFetch } from '../src/lib/api.js';
import * as google from '../src/lib/googleIntegrations.js';

test('no-content deletes succeed without parsing an empty body', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 204 }));
  assert.equal(await apiFetch('/api/v1/integrations/google/sources/an-id', { method: 'DELETE' }), null);
});

test('Google connection feedback names the permission or next step for each outcome', () => {
  const classroom = { id: 'classroom', name: 'Google Classroom' };
  const drive = { id: 'drive', name: 'Google Drive' };
  const message = (result) => google.googleConnectionMessage(classroom, result);
  assert.match(message('missing_permissions'), /services/i);
  assert.match(message('missing_permissions'), /courses.*classwork.*grades/i);
  assert.match(message('missing_draft_permission'), /material.*manag(e|ing) coursework/i);
  assert.doesNotMatch(message('missing_draft_permission'), /services|read permissions/i);
  assert.match(google.googleConnectionMessage(drive, 'missing_permissions'), /drive files/i);
  assert.match(message('offline_access_missing'), /keep Google Classroom connected/i);
  assert.match(message('denied'), /ended without approval/i);
  assert.match(message('blocked'), /administrator/i);
  assert.match(message('account_mismatch'), /Classroom account.*drafts/i);
  assert.doesNotMatch(message('account_mismatch'), /Drive/);
  assert.doesNotMatch(message('failed'), /declined|denied|canceled/i);
  assert.equal(message('connected'), 'Google Classroom connected.');
});

test('Classroom consent returns to the selected Create preview', async (t) => {
  const data = new Map();
  const sessionStorage = {
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value),
    removeItem: (key) => data.delete(key),
  };
  const previousWindow = globalThis.window;
  globalThis.window = { location: { pathname: '/create', search: '', assign() {} }, sessionStorage };
  t.after(() => {
    if (previousWindow === undefined) delete globalThis.window;
    else globalThis.window = previousWindow;
  });
  t.mock.method(globalThis, 'fetch', async () => Response.json({ authorization_url: 'https://accounts.google.com/' }));

  const resume = { type: 'classroom_draft', assignment_id: 'slides-id' };
  const returnPath = '/create?thread=thread-id&artifact=slides-id';
  await google.connectAndReturn('classroom', { write: true, resume, returnPath });
  assert.equal(google.takeGoogleReturn('connected'), returnPath);
  assert.deepEqual(google.takeResume((step) => step.assignment_id === 'slides-id'), resume);
});

test('unsuccessful Google consent keeps the return link and clears pending retries', (t) => {
  const data = new Map();
  const sessionStorage = {
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value),
    removeItem: (key) => data.delete(key),
  };
  const previousWindow = globalThis.window;
  globalThis.window = { sessionStorage };
  t.after(() => {
    if (previousWindow === undefined) delete globalThis.window;
    else globalThis.window = previousWindow;
  });

  const resume = { type: 'classroom_draft', assignment_id: 'one' };
  const saved = JSON.stringify({ path: '/assignments/one', at: Date.now(), resume });
  sessionStorage.setItem('lulia.google.return', saved);
  sessionStorage.setItem('lulia.google.resume', JSON.stringify(resume));
  assert.equal(google.takeGoogleReturn('missing_permissions'), '/assignments/one');
  assert.equal(google.takeResume(() => true), null);

  sessionStorage.setItem('lulia.google.return', saved);
  assert.equal(google.takeGoogleReturn('missing_draft_permission'), '/assignments/one');
  assert.equal(google.takeResume(() => true), null);

  const assignmentId = '00000000-0000-4000-8000-000000000001';
  google.persistDraftReturn(assignmentId);
  assert.equal(google.takeDraftReturn('missing_draft_permission'), assignmentId);
  assert.equal(google.takeDraftReturn('missing_draft_permission'), null);
  google.persistDraftReturn(assignmentId);
  assert.equal(google.takeDraftReturn('denied'), null);

  sessionStorage.setItem('lulia.google.return', saved);
  assert.equal(google.takeGoogleReturn('connected'), '/assignments/one');
  assert.deepEqual(google.takeResume(() => true), resume);
  assert.equal(google.takeResume(() => true), null);
});
