import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import babel from 'next/dist/compiled/babel/parser.js';

const srcRoot = fileURLToPath(new URL('../src/', import.meta.url));
// Static sheet previews disable scripts. These two readers need DOM access to
// resize a sheet or translate a click into a question number.
const allowedFlags = {
  'app/prebuilt/page.jsx': ['allow-scripts'],
  'components/create/ArtifactPane.jsx': ['allow-same-origin'],
  'components/sheets/ClickableSheet.jsx': ['allow-same-origin'],
  'components/sheets/EditableSlides.jsx': ['allow-same-origin'],
};

function* sourceFiles(directory) {
  for (const entry of readdirSync(directory, { withFileTypes: true })) {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) yield* sourceFiles(path);
    else if (/\.[cm]?[jt]sx?$/.test(entry.name)) yield path;
  }
}

function* inlineFrames(node) {
  if (!node || typeof node !== 'object') return;
  if (node.type === 'JSXOpeningElement' && node.name.name === 'iframe'
      && node.attributes.some(attribute => attribute.name?.name === 'srcDoc')) yield node;
  for (const value of Object.values(node)) {
    if (Array.isArray(value)) {
      for (const child of value) yield* inlineFrames(child);
    } else if (value?.type) {
      yield* inlineFrames(value);
    }
  }
}

test('inline dashboard previews declare a restrictive sandbox', () => {
  const failures = [];
  for (const path of sourceFiles(srcRoot)) {
    const source = readFileSync(path, 'utf8');
    if (!source.includes('srcDoc')) continue;
    const file = relative(srcRoot, path).replaceAll('\\', '/');
    const plugins = /\.tsx?$/.test(path) ? ['jsx', 'typescript'] : ['jsx'];
    const ast = babel.parse(source, { sourceType: 'unambiguous', plugins });

    for (const frame of inlineFrames(ast)) {
      const location = `${file}:${frame.loc.start.line}`;
      const sandboxes = frame.attributes.filter(attribute => attribute.name?.name === 'sandbox');
      const sandbox = sandboxes[0];
      if (sandboxes.length !== 1 || sandbox.value?.type !== 'StringLiteral') {
        failures.push(`${location} requires one literal sandbox`);
        continue;
      }
      if (frame.attributes.slice(frame.attributes.indexOf(sandbox) + 1)
        .some(attribute => attribute.type === 'JSXSpreadAttribute')) {
        failures.push(`${location} has props that can override its sandbox`);
      }
      const flags = sandbox.value.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      const unexpected = flags.filter(flag => !(allowedFlags[file] ?? []).includes(flag));
      if (unexpected.length) failures.push(`${location} grants ${unexpected.join(', ')}`);
    }
  }
  assert.deepEqual(failures, []);
});
