import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { officeIconPath } from '../src/lib/officeProducts.mjs';
import { googleIconPath } from '../src/lib/googleProducts.mjs';
import { filesFor, groupsFor } from '../src/lib/makeChoices.mjs';

test('Office downloads use the matching app, including both PowerPoint styles and student slides', () => {
  assert.equal(officeIconPath('docx'), '/icons/microsoft-word.svg');
  assert.equal(officeIconPath('xlsx'), '/icons/microsoft-excel.svg');
  for (const key of ['pptx', 'pptx-edit', 'pptx-look', 'student-slides-pptx']) {
    assert.equal(officeIconPath(key), '/icons/microsoft-powerpoint.svg');
  }
});

test('Google exports, PDF, CSV and unknown types stay separate from Office downloads', () => {
  for (const key of ['doc', 'sheet', 'slides', 'student_slides', 'form', 'csv', 'pdf',
    'student_pdf', 'slide_deck', 'toString', '__proto__', null, undefined]) {
    assert.equal(officeIconPath(key), null);
  }
  for (const driveOn of [false, true]) {
    for (const item of groupsFor(driveOn).flatMap(group => group.items)) {
      for (const { id } of filesFor(item, driveOn)) {
        const icons = [officeIconPath(id), googleIconPath(id)].filter(Boolean);
        assert.equal(icons.length, id === 'pdf' ? 0 : 1, id);
      }
    }
  }
});

test('Office artwork is local, self-contained SVG', () => {
  for (const format of ['docx', 'xlsx', 'pptx']) {
    const path = officeIconPath(format);
    const svg = readFileSync(new URL('../public' + path, import.meta.url), 'utf8');
    assert.match(svg, /^<svg\b/);
    assert.doesNotMatch(svg, /<script|<foreignObject|<image\b|href=["'](?!#)|url\((?!#)/i);
  }
});
