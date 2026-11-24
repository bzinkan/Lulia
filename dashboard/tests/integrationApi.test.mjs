import test from 'node:test';
import assert from 'node:assert/strict';
import { apiFetch } from '../src/lib/api.js';

test('no-content deletes succeed without parsing an empty body', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 204 }));
  assert.equal(await apiFetch('/api/v1/integrations/google/sources/an-id', { method: 'DELETE' }), null);
});
