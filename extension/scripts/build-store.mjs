// Builds the copy uploaded to the Chrome Web Store: extension/dist/.
//   node extension/scripts/build-store.mjs
// The store copy differs from the unpacked one in two ways only:
//   * no "key": the store assigns the real ID (and refuses a manifest with a key);
//   * no localhost in externally_connectable: only lulialessonlab.com can ask it
//     for a reading.
// Zip the dist folder's contents (not the folder) for the upload, e.g. in PowerShell:
//   Compress-Archive -Path extension/dist/* -DestinationPath lulia-for-chrome.zip -Force
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const dist = fileURLToPath(new URL('../dist/', import.meta.url));
const FILES = ['background.js', 'handoff.mjs', 'popup.css', 'popup.html', 'popup.js', 'reportPage.mjs', 'icons'];

export function storeManifest(manifest) {
  const { key, ...rest } = manifest;
  void key;
  const matches = rest.externally_connectable.matches.filter((pattern) => !/^https?:\/\/localhost[:/]/.test(pattern));
  return { ...rest, externally_connectable: { ...rest.externally_connectable, matches } };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  rmSync(dist, { recursive: true, force: true });
  mkdirSync(dist, { recursive: true });
  for (const name of FILES) cpSync(root + name, dist + name, { recursive: true });
  const manifest = storeManifest(JSON.parse(readFileSync(root + 'manifest.json', 'utf8')));
  writeFileSync(dist + 'manifest.json', JSON.stringify(manifest, null, 2) + '\n');
  console.log('Wrote ' + dist + ' (version ' + manifest.version + ')');
}
