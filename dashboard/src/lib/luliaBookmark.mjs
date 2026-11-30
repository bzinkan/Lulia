// "🟧 Lulia": the one bookmark a teacher keeps on the bookmarks bar (Phase 104). It used to be two, 🟧 Lulia Fill
// (Phase 101: Lulia's scores into OptionC's grades page) and 🟧 Lulia IXL (IXL's Score Grid into Lulia). Clicked, it
// looks at the page it is on: on IXL it reads the Score Grid (ixlGrid.mjs, IXL_READER_SOURCE); on HMH Ed it reads a
// program's lessons or a lesson's I Can and standards (hmhContents.mjs, HMH_READER_SOURCE, Phase 106); anywhere else
// it is Lulia Fill (schoolFill.mjs, FILL_SOURCE), which fills a grades page or says what page it needs. Each part keeps
// its own rules: the IXL and HMH parts hand their reading only to the Lulia window they open, and Fill never presses
// Save Grades.
import { HMH_READER_SOURCE } from './hmhContents.mjs';
import { IXL_READER_SOURCE } from './ixlGrid.mjs';
import { FILL_SOURCE } from './schoolFill.mjs';

export const LULIA_BOOKMARK_NAME = '🟧 Lulia';
// Set on a computer once the teacher says the bookmark is on their bar; every setup screen reads it.
export const LULIA_BOOKMARK_READY = 'lulia.bookmark';
// Raised when the bookmark learns a new site, so a setup screen asks for it to be dragged again (2: HMH Ed; 3: it clicks through HMH for what the calendar needs; 4: lesson pieces and student book pages; 5: a second click replaces the first, and OptionC's page is checked for the class's subject).
export const LULIA_BOOKMARK_VERSION = 5;

// A bookmark's address is code on one line, so every statement ends in a semicolon and there are no line comments.
const WRAPPER = String.raw`function lulia() {
  var readIxl = __IXL__;
  var readHmh = __HMH__;
  var fillScores = __FILL__;
  if (/(^|\.)ixl\.com$/.test(location.hostname)) { readIxl(); return; }
  if (/(^|\.)hmhco\.com$/.test(location.hostname)) { readHmh(); return; }
  fillScores();
}`;

/** The bookmark's address for this Lulia (the origin the IXL and HMH parts hand their reading to). */
export function luliaBookmarkHref(origin) {
  if (!/^https?:\/\/[a-z0-9.-]+(?::\d+)?$/i.test(String(origin || ''))) throw new Error('Lulia origin');
  const code = WRAPPER
    .replace('__IXL__', () => IXL_READER_SOURCE.replace('__LULIA_ORIGIN__', () => origin))
    .replace('__HMH__', () => HMH_READER_SOURCE.replace('__LULIA_ORIGIN__', () => origin))
    .replace('__FILL__', () => FILL_SOURCE);
  const line = ('(' + code + ')()').replace(/\s+/g, ' ');
  return 'javascript:' + line.replace(/%/g, '%25').replace(/#/g, '%23').replace(/"/g, '%22');
}
