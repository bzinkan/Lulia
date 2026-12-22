import assert from 'node:assert/strict';
import test from 'node:test';
import { checkedSample, previewCandidate, watchSamples } from '../src/lib/materialPreviews.mjs';

const id = n => '18f506dc-413f-4193-bcd1-' + String(n).padStart(12, '0');
const prompt = 'Which pot is heavier?';
const sample = n => ({ id: id(n), version: 2, prompt });

test('only eligible completed native material can request a preview', () => {
  const base = { ...sample(1), preview_candidate: true, type: 'assignment', category: 'print', status: 'complete' };
  assert.ok(previewCandidate(base));
  assert.ok(previewCandidate({ ...base, category: 'slides' }));
  for (const change of [{ type: 'plan' }, { category: 'activities' }, { preview_candidate: undefined },
    { status: 'ready' }, { version: 0 }, { id: '../bad-id' }, { preview_candidate: 'true' }]) {
    assert.equal(previewCandidate({ ...base, ...change }), false);
  }
});

test('accept only plain student fields, the right revision and a bounded local table or PNG', () => {
  const base = { ...sample(1), student_html: '<img>', key: 'secret', notes: 'secret', url: 'https://example.test' };
  assert.deepEqual(checkedSample(base, 2), { prompt, version: 2 });
  assert.equal(checkedSample(base, 3), null);
  const table = [['Pot', 'Mass (g)'], ['A', '30'], ['B', '31']];
  assert.deepEqual(checkedSample({ ...base, table }, 2), { prompt, version: 2, table });
  const png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB';
  assert.deepEqual(checkedSample({ ...base, png, alt: 'A dot' }, 2),
    { prompt, version: 2, image: 'data:image/png;base64,' + png, alt: 'A dot' });
  for (const change of [{ png: 'https://example.test/image', alt: 'ex' }, { png: 'data:image/svg+xml;base64,evil' },
    { png }, { prompt: '<b>title</b>' }, { prompt: '' }, { prompt: 'a'.repeat(421) }, { png, table, alt: 'a' },
    { table: [['A'], ['B', 'C']] }, { table: [['A'], [null]] }, { table: [['A'], [{ key: 'secret' }]] }]) {
    assert.equal(checkedSample({ ...base, ...change }, 2), null);
  }
});

test('a teaching sample accepts only a bounded title and student bullet text', () => {
  const base = { ...sample(0), prompt: 'Compare paths', bullets: ['Start in the corner.', 'Trace each edge.'] };
  assert.deepEqual(checkedSample({ ...base, notes: 'Hidden', worked_example: 'Hidden' }, 2),
    { prompt: base.prompt, version: 2, bullets: base.bullets });
  for (const bullets of [null, 'not a list', [], ['one'], [' ', 'two'], ['a', '<img>'], ['a', {}],
    ['a', 'x'.repeat(181)], Array(5).fill('yes')]) {
    assert.equal(checkedSample({ ...base, bullets }, 2), null);
  }
  assert.equal(checkedSample({ ...base, prompt: 'a'.repeat(121) }, 2), null);
});

function fixture(count, classId) {
  const targets = Array.from({ length: count }, (_, i) => ({ dataset: { sampleId: id(i), sampleVersion: '2' } }));
  const requests = [], published = [], observed = new Set();
  let changed;
  class Observer {
    constructor(onChange) { changed = onChange; }
    observe(target) { observed.add(target); }
    unobserve(target) { observed.delete(target); }
    disconnect() { observed.clear(); }
  }
  function request(path, options) {
    return new Promise((resolve, reject) => {
      const url = new URL(path, 'https://local.test');
      assert.equal(url.pathname, '/api/v1/library/work/previews');
      requests.push({ query: url.searchParams, options, resolve, reject });
    });
  }
  const stop = watchSamples({ querySelectorAll: () => targets }, classId, request, batch => published.push(batch), Observer);
  const show = (nodes, isIntersecting = true) => changed(nodes.map(target => ({ target, isIntersecting })));
  return { targets, requests, published, observed, stop, show };
}

const settle = () => new Promise(resolve => setImmediate(resolve));

test('only visible cards, one bounded batch at a time, with out-of-scope and stale results dropped', async () => {
  const { targets, requests, published, observed, show, stop } = fixture(16, id(60));
  assert.equal(requests.length, 0);
  assert.equal(observed.size, 16);
  show(targets.slice(0, 14));
  assert.equal(requests.length, 1);
  const first = requests[0];
  assert.equal(first.query.get('class_id'), id(60));
  assert.equal(first.query.getAll('ids').length, 12);
  assert.equal(first.options.cache, 'no-store');
  show([targets[12]], false);
  first.resolve({ items: [sample(0), { ...sample(1), version: 3 }, sample(14)] });
  await settle();
  assert.deepEqual(published[0][id(0)], { prompt, version: 2 });
  assert.equal(published[0][id(1)], null);
  assert.equal(published[0][id(2)], null); // absent, e.g. unsupported image source
  assert.equal(published[0][id(14)], undefined);
  assert.deepEqual(requests[1].query.getAll('ids'), [id(13)]);
  requests[1].reject(new Error('Unavailable'));
  await settle();
  assert.equal(published.length, 1);
  show([targets[12]]);
  assert.deepEqual(requests[2].query.getAll('ids'), [id(12)]);
  stop();
  assert.equal(observed.size, 0);
});

test('leaving the unfiled view cancels the old request and ignores a late response', async () => {
  const { targets, requests, published, observed, show, stop } = fixture(2, null);
  show(targets);
  assert.equal(requests[0].query.has('class_id'), false);
  stop();
  assert.equal(observed.size, 0);
  assert.equal(requests[0].options.signal.aborted, true);
  requests[0].resolve({ items: [sample(0), sample(1)] });
  await settle();
  assert.deepEqual(published, []);
});
