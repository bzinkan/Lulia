import assert from 'node:assert/strict';
import test from 'node:test';
import { createWorkerChannel, tsvTokens } from '../src/components/report-share/reportOcr.mjs';

class MockWorker extends EventTarget {
  events = [];
  terminated = false;

  postMessage(data, transfer) {
    this.events.push({ data, transfer });
  }

  terminate() {
    this.terminated = true;
  }

  respond(status, data) {
    const { action, jobId } = this.events.at(-1).data;
    this.dispatchEvent(new MessageEvent('message', { data: { status, action, jobId, data } }));
  }
}

test('closing the reader immediately terminates initialization and rejects pending work', async () => {
  const worker = new MockWorker();
  const channel = createWorkerChannel(worker);
  const pending = channel.call('load', {});
  channel.close();
  await assert.rejects(pending, /closed/);
  await assert.rejects(channel.call('load', {}), /closed/);
  assert.equal(worker.terminated, true);
});

test('language initialization errors are surfaced and no engine payload leaks into the error', async () => {
  const worker = new MockWorker();
  const channel = createWorkerChannel(worker);
  const pending = channel.call('loadLanguage', {});
  worker.respond('reject', 'untrusted engine detail');
  await assert.rejects(pending, (error) => error.message === 'The local report reader could not finish.');
  channel.close();
});

test('only word geometry and OCR confidence are returned, without raw line formatting', () => {
  const text = '5\t1\t1\t1\t1\t1\t42\t19\t39\t12\t95.4\t80';
  assert.deepEqual(tsvTokens(text), [{ text: '80', x: 42, y: 19, width: 39, height: 12, confidence: 95.4 }]);
});
