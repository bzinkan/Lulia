// Build the unpacked reader for testing or Chrome Web Store submission.
import { constants, copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { isAbsolute, join } from 'node:path';
import { luliaBookmarkCode } from '../../dashboard/src/lib/luliaBookmark.mjs';

import { readerActions } from '../../dashboard/src/lib/readerActions.mjs';
import { scoreTablePicker } from './score-table.js';
import { recognizeScores } from './score-recognition.js';
import { bundlePicker } from './bundle-picker.mjs';

const output = process.argv[2];
if (!output || !isAbsolute(output) || (existsSync(output) && readdirSync(output).length > 0)) {
  throw new Error('Pass a new or empty absolute output directory.');
}

const code = luliaBookmarkCode('https://lulialessonlab.com', 'extension');
mkdirSync(output, { recursive: true });
for (const name of ['manifest.json', 'background.js', 'optioncMatches.mjs', 'manual.html']) {
  copyFileSync(new URL(name, import.meta.url), join(output, name), constants.COPYFILE_EXCL);
}

// The isolated picker needs no remote assets or resources exposed to host pages.
const dashboard = new URL('../../dashboard/public/', import.meta.url);
const read = (name, encoding = 'utf8') => readFileSync(new URL(name, dashboard), encoding);
const logo = readFileSync(new URL('icons/books.svg', import.meta.url), 'utf8');
writeFileSync(join(output, 'score-table.js'),
  '(() => {\n' + recognizeScores + '\nreturn (' + scoreTablePicker + ')(' + JSON.stringify(logo) + ');\n})();\n', { flag: 'wx' });
const assets = {
  logo,
  css: readFileSync(new URL('video-picker.css', import.meta.url), 'utf8'),
  sky: readFileSync(new URL('video-sky.svg', import.meta.url), 'utf8'),
  icons: Object.fromEntries(readerIcons()),
  sans: read('fonts/dm-sans.woff2', 'base64'),
  serif: read('fonts/instrument-serif.woff2', 'base64'),
};
function readerIcons() {
  const files = new Set(Object.values(readerActions).flat().map(card => card[3]));
  return [...files].map(name => [name, name.endsWith('.svg') ? read('icons/' + name)
    : 'data:image/png;base64,' + read('icons/' + name, 'base64')]);
}
writeFileSync(join(output, 'video-picker.js'), bundlePicker(assets), { flag: 'wx' });
writeFileSync(join(output, 'font-licenses.txt'),
  [read('fonts/dm-sans-license.txt'), read('fonts/instrument-serif-license.txt')].join('\n\n'), { flag: 'wx' });

for (const name of ['scoreTableImport.mjs', 'readerActions.mjs', 'readerSourceTransfer.mjs']) {
  copyFileSync(new URL('../../dashboard/src/lib/' + name, import.meta.url), join(output, name), constants.COPYFILE_EXCL);
}
for (const [action] of [...readerActions.report, ...readerActions.gradebook]) {
  const script = luliaBookmarkCode('https://lulialessonlab.com', 'extension', action);
  writeFileSync(join(output, 'reader-' + action + '.js'), script + '\n', { flag: 'wx' });
}
copyFileSync(new URL('../../dashboard/src/lib/readerVideoTransfer.mjs', import.meta.url),
  join(output, 'reader-video-data.mjs'), constants.COPYFILE_EXCL);
mkdirSync(join(output, 'icons'));
for (const size of [16, 32, 48, 128]) {
  const name = 'icon' + size + '.png';
  copyFileSync(new URL('./icons/' + name, import.meta.url), join(output, 'icons', name), constants.COPYFILE_EXCL);
}
writeFileSync(join(output, 'reader.js'), code + '\n', { flag: 'wx' });
console.log('Built Lulia Reader in ' + output);
