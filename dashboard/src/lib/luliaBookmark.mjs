// "🟧 Lulia": the one bookmark a teacher keeps on the bookmarks bar (Phase 104). It used to be two, 🟧 Lulia Fill
// (Phase 101: Lulia's scores into OptionC's grades page) and 🟧 Lulia IXL (IXL's Score Grid into Lulia). Clicked, it
// looks at the page it is on: on IXL it reads the Score Grid (ixlGrid.mjs, IXL_READER_SOURCE); on HMH Ed it reads a
// program's lessons or a lesson's I Can and standards. On OptionC it reads the class gradebook or opens Fill on
// the assignment entry page. Readers hand results to the Lulia window they open. Fill never presses Save Grades; on
// the teacher's press it hands Lulia the names it could not find, to check their spelling (Phase 187, schoolFill.mjs).
import { HMH_READER_SOURCE } from './hmhContents.mjs';
import { IXL_READER_SOURCE } from './ixlGrid.mjs';
import { OPTIONC_READER_SOURCE } from './optioncImport.mjs';
import { optioncClassLabel, readOptioncOverview } from './optioncOverview.mjs';
import { READER_FILL_SOURCE } from './readerGradeFill.mjs';
import { FILL_SOURCE } from './schoolFill.mjs';

export const LULIA_BOOKMARK_NAME = '🟧 Lulia';
// Set on a computer once the teacher says the bookmark is on their bar; every setup screen reads it.
export const LULIA_BOOKMARK_READY = 'lulia.bookmark';
// Raised when the bookmark's own code changes in a way a teacher should have; Settings always holds the newest, and says
// what is new since the one this computer has (BOOKMARK_CHANGES).
export const LULIA_BOOKMARK_VERSION = 9;
export const BOOKMARK_CHANGES = [
  [9, 'If Chrome blocks the Lulia window, you can open it from a button on the page.'],
  [8, 'When OptionC spells a student’s name another way, it checks with Lulia, which corrects its class list and fills that score.'],
  [7, 'It brings scores from your OptionC class gradebook into Lulia for you to review.'],
  [6, 'It tells Lulia which version you have, so Lulia can say when there is a newer one.'],
  [5, 'It checks that OptionC is on the right class before it fills, and a second click in HMH replaces the first.'],
  [4, 'In HMH it reads each lesson’s printable pieces and your student book’s page numbers.'],
  [3, 'It clicks through HMH for you.'],
  [2, 'It reads HMH as well as IXL and OptionC.'],
];
// The version this computer's bookmark was last known to be: what it said itself when it was clicked (version 6 on), or
// the newest, when the teacher says they dragged it up.
export const BOOKMARK_VERSION_KEY = 'lulia.bookmark.version';
const LAST_SILENT_VERSION = 5;       // a bookmark before 6 says nothing about itself

/** What this computer has: { onBar, version, old }. Storage is window.localStorage; null in private mode. */
export function bookmarkHere(storage) {
  try {
    const onBar = storage.getItem(LULIA_BOOKMARK_READY) === '1';
    const version = onBar ? Number(storage.getItem(BOOKMARK_VERSION_KEY)) || 1 : 0;
    return { onBar, version, old: onBar && version < LULIA_BOOKMARK_VERSION };
  } catch { return { onBar: false, version: 0, old: false }; }
}

/** The teacher says the newest one is on their bar, or asks to set it up again. */
export function keepBookmark(storage, onBar) {
  try {
    storage.setItem(LULIA_BOOKMARK_READY, onBar ? '1' : '0');
    if (onBar) storage.setItem(BOOKMARK_VERSION_KEY, String(LULIA_BOOKMARK_VERSION));
  } catch { /* private mode */ }
}

/** A bookmark was clicked and said its version (an older one says none). Returns what this computer has now: the one that
 * was really clicked, whatever the teacher told Lulia before, because an old one may still be on the bar beside it. */
export function sawBookmark(storage, said) {
  try {
    const known = Number(storage.getItem(BOOKMARK_VERSION_KEY)) || 0;
    const version = Number.isInteger(said) && said > 0 ? said : Math.min(known || LAST_SILENT_VERSION, LAST_SILENT_VERSION);
    storage.setItem(LULIA_BOOKMARK_READY, '1');
    storage.setItem(BOOKMARK_VERSION_KEY, String(version));
  } catch { /* private mode */ }
  return bookmarkHere(storage);
}

/** What the newest bookmark does that this computer's does not. */
export const newSince = (version) => BOOKMARK_CHANGES.filter(([v]) => v > version).map(([, change]) => change);

// The sites the bookmark works on, in the card's words (Phase 142). Most teachers use none of them, so Settings names
// only the ones this teacher has used in Lulia (GET /bookmark/sites, tools/bookmark_sites.py) and keeps the card to one
// line for everyone else.
export const BOOKMARK_SITES = [
  ['ixl', 'IXL scores'],
  ['hmh', 'HMH lessons and student book pages'],
  ['optionc', 'OptionC grades'],
];

/** Describes the sites this teacher uses, or all supported sites when none is known. */
export function bookmarkPurpose(sites) {
  const used = BOOKMARK_SITES.filter(([id]) => sites?.[id]);
  const words = (used.length ? used : BOOKMARK_SITES).map(([, w]) => w);
  const list = words.length < 3 ? words.join(' and ') : `${words.slice(0, -1).join(', ')}, and ${words[words.length - 1]}`;
  return `One bookmark for ${list}.`;
}

/** What Settings shows: 'card' (the whole card), 'line' (one line that opens it) or 'wait' (nothing yet, so the card does
 * not flash). The whole card goes to a teacher who uses one of its sites, has the bookmark on this computer's bar, came
 * for it (#bookmark, where every "update it" link points) or opened it; and to everyone when the sites cannot be read
 * (sites false). `sites` is null and `here` null until they are known. */
export function bookmarkCard({ sites, here, cameFor = false, opened = false }) {
  if (cameFor || opened || here?.onBar || sites === false) return 'card';
  if (!sites || !here) return 'wait';
  return BOOKMARK_SITES.some(([id]) => sites[id]) ? 'card' : 'line';
}

// A bookmark's address is code on one line, so every statement ends in a semicolon and there are no line comments.
const WRAPPER = String.raw`function lulia() {
  var readIxl = __IXL__;
  var readHmh = __HMH__;
  var readOptionC = __OPTIONC__;
  var fillScores = __FILL__;
  var via = '__LULIA_VIA__';
  var retrying = false;
  var unsupported = function (message) {
    if (via === 'extension') { return 'unsupported'; }
    window.alert(message || 'Open your IXL Score Grid, HMH Ed, or an OptionC gradebook, then click Lulia again.');
  };
  function openLulia(url, name) {
    var id = 'lulia-send-to-lulia';
    var old = document.getElementById(id);
    if (old && old.type === 'button' && old.textContent === 'Send to Lulia') { old.remove(); }
    var tab;
    try { tab = window.open(url, name); } catch (err) {}
    if (tab && !tab.closed) { return tab; }
    if (retrying) { window.alert('Chrome still blocked the Lulia window. Allow pop-ups for this site, then click Lulia again.'); return; }
    var address = location.href;
    var button = document.createElement('button');
    button.id = id;
    button.type = 'button';
    button.textContent = 'Send to Lulia';
    button.style.cssText = 'position:fixed;right:16px;bottom:16px;z-index:2147483647;background:#fffbf5;color:#2b2118;border:2px solid #d86c52;border-radius:10px;padding:10px 14px;cursor:pointer';
    button.onclick = function (event) {
      if (!event.isTrusted || retrying) { return; }
      button.remove();
      if (location.href !== address) { return; }
      retrying = true;
      run();
    };
    document.body.appendChild(button);
  }
  function run() {
    __READER_GUARD__
    if (location.protocol !== 'https:' || location.port) { return unsupported(); }
    if (/(^|\.)ixl\.com$/.test(location.hostname)) {
      if (!/^\/analytics\/score-grid(?:\/|$)/.test(location.pathname)) { return unsupported('Open your IXL Score Grid, then click Lulia again.'); }
      return readIxl(openLulia);
    }
    if (/^(?:www\.)?hmhco\.com$/.test(location.hostname)) {
      if (!/^\/ui(?:\/|$)/.test(location.pathname) && !/^\/content\/.+?\/epub\/[A-Za-z0-9_.-]+\/?$/.test(location.pathname)) {
        return unsupported('Open HMH Ed (through Clever), then click Lulia again.');
      }
      return readHmh(openLulia);
    }
    if (/(^|\.)optionc\.com$/.test(location.hostname)) {
      if (document.querySelector('input[type="password"]')) { return unsupported(); }
      if (document.querySelector('table#tblAssignmentGrades input.points')) { fillScores(via); return; }
      return readOptionC(openLulia, unsupported);
    }
    return unsupported();
  }
  return run();
}`;

/** Executable page code shared by the bookmark and the packaged Chrome reader. */
export function luliaBookmarkCode(origin, via = 'bookmark', action = '') {
  if (via !== 'bookmark' && via !== 'extension') throw new Error('Lulia reader source');
  if (!/^https?:\/\/[a-z0-9.-]+(?::\d+)?$/i.test(String(origin || ''))) throw new Error('Lulia origin');
  const ixl = ['import_scores', 'support', 'reteach'].includes(action);
  const optionc = ['import_grades', 'fill_grades'].includes(action);
  if (action !== '' && (via !== 'extension' || (!ixl && !optionc))) throw new Error('Lulia reader action');
  const guard = ixl ? String.raw`if (!/(^|\.)ixl\.com$/.test(location.hostname) || document.querySelector('input[type=password]')) return unsupported();`
    : optionc ? String.raw`if (!/(^|\.)optionc\.com$/.test(location.hostname) ||
      !!document.querySelector('table#tblAssignmentGrades input.points') !== ${action === 'fill_grades'}) return unsupported();` : '';
  const scores = ixl ? IXL_READER_SOURCE.replace('grid: report', "action: '" + action + "', grid: report") : IXL_READER_SOURCE;
  // Only the requested Reader action needs the split gradebook parser. Keep bookmark URLs compact.
  const overview = action === 'import_grades'
    ? '(' + readOptioncOverview + ')(tables, { visible, shown, text, dateOf, report, summary, status }) ??' : '';
  const code = WRAPPER
    .replace('__READER_GUARD__', () => guard)
    .replace('__IXL__', () => scores.replace('__LULIA_ORIGIN__', () => origin))
    .replace('__HMH__', () => HMH_READER_SOURCE.replace('__LULIA_ORIGIN__', () => origin))
    .replace('__OPTIONC__', () => OPTIONC_READER_SOURCE.replace('__LULIA_ORIGIN__', () => origin))
    .replace('__OPTIONC_OVERVIEW__', () => overview)
    .replace('__OPTIONC_CLASS__', () => action === 'import_grades'
      ? '(' + optioncClassLabel + ')()' : 'classSelect?.selectedOptions[0]?.textContent')
    .replace('__FILL__', () => via === 'extension' ? READER_FILL_SOURCE : FILL_SOURCE.replace('__LULIA_ORIGIN__', () => origin));
  return ('(' + code.replace(/__LULIA_VERSION__/g, String(LULIA_BOOKMARK_VERSION)).replace(/__LULIA_VIA__/g, via) + ')()')
    .replace(/\s+/g, ' ');
}

/** Bookmark URLs encode the executable source once; packaged scripts use it directly. */
export function luliaBookmarkHref(origin) {
  const line = luliaBookmarkCode(origin);
  return 'javascript:' + line.replace(/%/g, '%25').replace(/#/g, '%23').replace(/"/g, '%22');
}
