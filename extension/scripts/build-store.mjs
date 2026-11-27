// Builds the copy uploaded to the Chrome Web Store: extension/dist/.
//   node extension/scripts/build-store.mjs
// The store copy differs from the unpacked one in two ways only:
//   * no "key": the store assigns the real ID (and refuses a manifest with a key);
//   * no localhost in externally_connectable: only lulialessonlab.com can ask it
//     for a reading.
// Zip the dist folder's contents (not the folder) for the upload, e.g. in PowerShell:
//   Compress-Archive -Path extension/dist/* -DestinationPath lulia-for-chrome.zip -Force
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { isAbsolute, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const defaultDist = fileURLToPath(new URL('../dist/', import.meta.url));
const FILES = ['background.js', 'bridge.mjs', 'bridgeRuntime.mjs', 'handoff.mjs', 'practice.mjs', 'schoolSafety.mjs', 'schoolBlockedHosts.mjs', 'sitePage.mjs', 'sitePolicy.mjs', 'siteWork.mjs', 'sidepanel.css', 'sidepanel.html', 'sidepanel.js', 'reportPage.mjs', 'resources.mjs', 'icons'];

export function storeManifest(manifest, {pilot = false} = {}) {
  const { key, ...rest } = manifest;
  const matches = rest.externally_connectable.matches.filter((pattern) => !/^https?:\/\/localhost[:/]/.test(pattern));
  if (pilot && !key) throw new Error('A pilot package needs the pinned public manifest key.');
  return { ...rest, ...(pilot && {key}), externally_connectable: { ...rest.externally_connectable, matches } };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const selected = process.env.LULIA_EXTENSION_DIST;
  const dist = selected || defaultDist;
  if (selected) {
    if (!isAbsolute(dist) || (existsSync(dist) && readdirSync(dist).length)) {
      throw new Error('Choose a new or empty absolute directory for LULIA_EXTENSION_DIST.');
    }
  } else {
    rmSync(defaultDist, {recursive:true, force:true});
  }
  mkdirSync(dist, { recursive: true });
  const workflowFiles=['agentPage.mjs','openPage.mjs','openView.mjs','tabTarget.mjs','classPoints.mjs','optioncGrades.mjs','optioncPanel.mjs','optioncPage.mjs','optioncRuntime.mjs'];
  for (const name of [...FILES,...workflowFiles]) cpSync(join(root,name), join(dist,name), { recursive: true });
  const manifest = storeManifest(JSON.parse(readFileSync(root + 'manifest.json', 'utf8')), {pilot:process.argv.includes('--pilot')});
  writeFileSync(join(dist,'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
  console.log('Wrote ' + dist + ' (version ' + manifest.version + ')');
}
