// "🟧 Lulia": the one bookmark a teacher keeps on the bookmarks bar (Phase 104). It used to be two, 🟧 Lulia Fill
// (Phase 101: Lulia's scores into OptionC's grades page) and 🟧 Lulia IXL (IXL's Score Grid into Lulia). Clicked, it
// looks at the page it is on: on IXL it reads the Score Grid (ixlGrid.mjs, IXL_READER_SOURCE); on HMH Ed it reads a
// program's lessons or a lesson's I Can and standards. On OptionC it reads the class gradebook or opens Fill on
// the assignment entry page. Readers hand results to the Lulia window they open. Fill never presses Save Grades; on
// the teacher's press it hands Lulia the names it could not find, to check their spelling (Phase 187, schoolFill.mjs).
import { HMH_READER_SOURCE } from './hmhContents.mjs';
import { IXL_READER_SOURCE } from './ixlGrid.mjs';
import { OPTIONC_READER_SOURCE } from './optioncImport.mjs';
import { FILL_SOURCE } from './schoolFill.mjs';

export const LULIA_BOOKMARK_NAME = '🟧 Lulia';
// Set on a computer once the teacher says the bookmark is on their bar; every setup screen reads it.
export const LULIA_BOOKMARK_READY = 'lulia.bookmark';
// Raised when the bookmark's own code changes in a way a teacher should have; Settings always holds the newest, and says
// what is new since the one this computer has (BOOKMARK_CHANGES).
export const LULIA_BOOKMARK_VERSION = 8;
export const BOOKMARK_CHANGES = [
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
  if (/(^|\.)ixl\.com$/.test(location.hostname)) { readIxl(); return; }
  if (/(^|\.)hmhco\.com$/.test(location.hostname)) { readHmh(); return; }
  if (location.protocol === 'https:' && /(^|\.)optionc\.com$/.test(location.hostname) && !document.querySelector('#tblAssignmentGrades')) {
    readOptionC(); return;
  }
  fillScores();
}`;

/** The bookmark's address for this Lulia (the origin the IXL and HMH parts hand their reading to). */
export function luliaBookmarkHref(origin) {
  if (!/^https?:\/\/[a-z0-9.-]+(?::\d+)?$/i.test(String(origin || ''))) throw new Error('Lulia origin');
  const code = WRAPPER
    .replace('__IXL__', () => IXL_READER_SOURCE.replace('__LULIA_ORIGIN__', () => origin))
    .replace('__HMH__', () => HMH_READER_SOURCE.replace('__LULIA_ORIGIN__', () => origin))
    .replace('__OPTIONC__', () => OPTIONC_READER_SOURCE.replace('__LULIA_ORIGIN__', () => origin))
    .replace('__FILL__', () => FILL_SOURCE.replace('__LULIA_ORIGIN__', () => origin));
  const line = ('(' + code.replace(/__LULIA_VERSION__/g, String(LULIA_BOOKMARK_VERSION)) + ')()').replace(/\s+/g, ' ');
  return 'javascript:' + line.replace(/%/g, '%25').replace(/#/g, '%23').replace(/"/g, '%22');
}
