import test from 'node:test';
import assert from 'node:assert/strict';
import { bookmarkHere, keepBookmark } from '../src/lib/luliaBookmark.mjs';
import { EXTENSION_VERSION_KEY, lastReaderMethod, recordReaderLaunch, readerAccessQuery, readerSite } from '../src/lib/readerLaunch.mjs';

function memory() {
  const values = new Map();
  return {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
  };
}

test('v8 handoffs without via and explicit bookmarks use the existing bookmark setup state', () => {
  const store = memory();
  assert.equal(lastReaderMethod(store, 'ixl'), null);
  const v8 = recordReaderLaunch(store, 'ixl', { bookmark: 8 });
  assert.equal(v8.via, 'bookmark');
  assert.equal(bookmarkHere(store).version, 8);
  assert.equal(lastReaderMethod(store, 'ixl'), 'bookmark');
  assert.equal(recordReaderLaunch(store, 'ixl', { via: 'bookmark', bookmark: 9 }).version, 9);
  assert.equal(store.getItem(EXTENSION_VERSION_KEY), null);
});

test('an extension records its own reader version and can coexist with an older or absent bookmark', () => {
  const store = memory();
  assert.deepEqual(recordReaderLaunch(store, 'ixl', { via: 'extension', bookmark: 9 }), { via: 'extension', version: 9 });
  assert.equal(lastReaderMethod(store, 'ixl'), 'extension');
  assert.equal(store.getItem(EXTENSION_VERSION_KEY), '9');
  assert.equal(bookmarkHere(store).onBar, false);
  recordReaderLaunch(store, 'ixl', { via: 'bookmark', bookmark: 7 });
  assert.equal(lastReaderMethod(store, 'ixl'), 'bookmark');
  recordReaderLaunch(store, 'ixl', { via: 'extension', bookmark: 10 });
  assert.equal(bookmarkHere(store).version, 7);
  assert.equal(store.getItem(EXTENSION_VERSION_KEY), '10');
  keepBookmark(store, false);
  assert.equal(store.getItem(EXTENSION_VERSION_KEY), '10');
});

test('unknown launch metadata does not register an installed method; blocked storage still permits the reading', () => {
  const store = memory();
  assert.equal(recordReaderLaunch(store, 'ixl', { via: 'other', bookmark: 9 }), null);
  assert.equal(lastReaderMethod(store, 'ixl'), null);
  assert.equal(recordReaderLaunch(store, 'ixl', { via: 'extension', bookmark: 'bad' }).via, 'extension');
  assert.equal(store.getItem(EXTENSION_VERSION_KEY), null);
  assert.deepEqual(recordReaderLaunch(null, 'ixl', { via: 'extension', bookmark: 9 }), { via: 'extension', version: 9 });
});

test('sign-in guidance recognizes only known receiver routes', () => {
  assert.equal(readerSite('/grades/ixl'), 'IXL');
  assert.equal(readerSite('/curriculum/hmh'), 'HMH');
  assert.equal(readerSite('/grades/optionc'), 'OptionC');
  assert.equal(readerSite('/grades/score-table'), 'score report');
  assert.equal(readerSite('/create'), 'video');
  assert.equal(readerSite('/grades'), null);
  assert.equal(readerSite('/grades/ixl/other'), null);
});

test('only a Reader video opens the Create reminder and no ticket or user path reaches sign-in', () => {
  const hash = '#reader-video=806ab733-2964-4406-a07b-504f4532752f';
  assert.equal(readerAccessQuery('/create', hash), '?reader=%2Fcreate');
  assert.equal(readerAccessQuery('/create', hash.replace('video', 'source')), '?reader=source');
  assert.equal(readerSite('source'), 'reading or lesson');
  assert.equal(readerAccessQuery('/grades/optionc', '#private'), '?reader=%2Fgrades%2Foptionc');
  for (const value of ['', '#anything', hash + '&next=other', '#reader-video=bad']) {
    assert.equal(readerAccessQuery('/create', value), '');
  }
  for (const path of ['/create/other', '/create?link=abc', '//other.example', 'https://other.example/create']) {
    assert.equal(readerAccessQuery(path, hash), '');
  }
});

test('each job remembers its own method, including the two OptionC jobs', () => {
  const store = memory();
  recordReaderLaunch(store, 'ixl', { via: 'extension', bookmark: 9 });
  assert.equal(lastReaderMethod(store, 'hmh'), null);
  recordReaderLaunch(store, 'hmh', { bookmark: 8 });
  assert.equal(lastReaderMethod(store, 'ixl'), 'extension');
  recordReaderLaunch(store, 'optionc-import', { bookmark: 8 });
  recordReaderLaunch(store, 'optionc-fill', { via: 'extension', bookmark: 9 });
  assert.equal(lastReaderMethod(store, 'optionc-import'), 'bookmark');
  assert.equal(lastReaderMethod(store, 'optionc-fill'), 'extension');
  assert.equal(lastReaderMethod(store, 'hmh'), 'bookmark');
});
