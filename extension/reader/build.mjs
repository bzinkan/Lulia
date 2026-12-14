// Build the unpacked reader for testing or Chrome Web Store submission.
import { constants, copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { isAbsolute, join } from 'node:path';
import { luliaBookmarkCode } from '../../dashboard/src/lib/luliaBookmark.mjs';

const output = process.argv[2];
if (!output || !isAbsolute(output) || (existsSync(output) && readdirSync(output).length > 0)) {
  throw new Error('Pass a new or empty absolute output directory.');
}

const code = luliaBookmarkCode('https://lulialessonlab.com', 'extension');
mkdirSync(output, { recursive: true });
for (const name of ['manifest.json', 'background.js', 'score-table.js']) {
  copyFileSync(new URL(name, import.meta.url), join(output, name), constants.COPYFILE_EXCL);
}

// The isolated picker needs no remote assets or resources exposed to host pages.
const dashboard = new URL('../../dashboard/public/', import.meta.url);
const read = (name, encoding = 'utf8') => readFileSync(new URL(name, dashboard), encoding);
const assets = {
  css: readFileSync(new URL('video-picker.css', import.meta.url), 'utf8'),
  sky: readFileSync(new URL('video-sky.svg', import.meta.url), 'utf8'),
  worksheet: read('icons/worksheet.svg'),
  slide_deck: read('icons/chalkboard.svg'),
  sans: read('fonts/dm-sans.woff2', 'base64'),
  serif: read('fonts/instrument-serif.woff2', 'base64'),
};
const picker = readFileSync(new URL('video-picker.js', import.meta.url), 'utf8');
const marker = '/* READER_ASSETS */ {}';
if (!picker.includes(marker)) throw new Error('Missing video picker asset placeholder.');
writeFileSync(join(output, 'video-picker.js'), picker.replace(marker, () => JSON.stringify(assets)), { flag: 'wx' });
writeFileSync(join(output, 'font-licenses.txt'),
  [read('fonts/dm-sans-license.txt'), read('fonts/instrument-serif-license.txt')].join('\n\n'), { flag: 'wx' });

copyFileSync(new URL('../../dashboard/src/lib/scoreTableImport.mjs', import.meta.url),
  join(output, 'score-table-data.mjs'), constants.COPYFILE_EXCL);
copyFileSync(new URL('../../dashboard/src/lib/readerVideoTransfer.mjs', import.meta.url),
  join(output, 'reader-video-data.mjs'), constants.COPYFILE_EXCL);
mkdirSync(join(output, 'icons'));
for (const size of [16, 32, 48, 128]) {
  const name = 'icon' + size + '.png';
  copyFileSync(new URL('../icons/' + name, import.meta.url), join(output, 'icons', name), constants.COPYFILE_EXCL);
}
writeFileSync(join(output, 'reader.js'), code + '\n', { flag: 'wx' });
console.log('Built Lulia Reader in ' + output);
