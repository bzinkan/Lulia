import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { GOOGLE_PLACES, googleChoicesFor } from '../src/lib/googleChoices.mjs';
import { googleIconPath, googleProductForUrl } from '../src/lib/googleProducts.mjs';
import { filesFor, groupsFor } from '../src/lib/makeChoices.mjs';

test('export menus and material buttons agree on the Google destination', () => {
  const expected = { doc: 'docs', sheet: 'sheets', student_slides: 'slides', slides: 'slides', form: 'forms' };
  for (const key of Object.keys(GOOGLE_PLACES)) {
    assert.equal(googleIconPath(key), `/icons/google-${expected[key]}.svg`);
  }
  for (const item of groupsFor(true).flatMap(group => group.items)) {
    for (const file of filesFor(item, true)) {
      assert.equal(googleIconPath(file.id), file.google ? googleIconPath(file.google) : null, file.label);
    }
    for (const { kind } of googleChoicesFor(item.template)) {
      assert.ok(googleIconPath(kind), kind);
    }
  }
  assert.equal(googleIconPath('google_form'), googleIconPath('form'));
  assert.equal(googleIconPath('google_slides'), googleIconPath('student_slides'));
});

test('office downloads, Lulia previews and unknown products never get Google icons', () => {
  for (const kind of ['pdf', 'xlsx', 'docx', 'pptx', 'pptx-edit', 'pptx-look', 'student-slides-pptx',
    'csv', 'worksheet', 'slide_deck', 'toString', '__proto__', null, undefined]) {
    assert.equal(googleIconPath(kind), null);
  }
});

test('file links use their allowed Google host and editor, never the query string', () => {
  for (const [path, expected] of [
    ['docs.google.com/presentation/d/id/edit', 'slides'],
    ['docs.google.com/forms/d/id/viewform', 'forms'],
    ['docs.google.com/document/d/id/edit', 'docs'],
    ['docs.google.com/spreadsheets/d/id/edit', 'sheets'],
    ['drive.google.com/file/d/id/view?next=/presentation/', 'drive'],
    ['classroom.google.com/c/id', 'classroom'],
  ]) assert.equal(googleProductForUrl(`https://${path}`), expected);
  for (const link of [null, '/document/', 'http://docs.google.com/forms/', 'https://docs.google.com.example.com/presentation/']) {
    assert.equal(googleProductForUrl(link), null);
  }
});

test('Google controls use bundled SVGs with no external image dependencies', () => {
  for (const product of ['google', 'drive', 'classroom', 'docs', 'sheets', 'slides', 'forms']) {
    const path = googleIconPath(product);
    assert.match(path, /^\/icons\/google(?:-[a-z]+)?\.svg$/);
    const svg = readFileSync(new URL(`../public${path}`, import.meta.url), 'utf8');
    assert.match(svg, /<svg\b/);
    assert.doesNotMatch(svg, /<script|<foreignObject|<image\b|href=["'](?!#)|url\((?!#)/i);
  }
});
