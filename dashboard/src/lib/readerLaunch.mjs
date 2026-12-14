import { sawBookmark } from './luliaBookmark.mjs';
import { readerSourceToken } from './readerSourceTransfer.mjs';
import { readerVideoToken } from './readerVideoTransfer.mjs';

const JOBS = new Set(['ixl', 'hmh', 'optionc-import', 'optionc-fill']);
const methodKey = (job) => 'lulia.reader.lastMethod.' + job;
export const EXTENSION_VERSION_KEY = 'lulia.reader.extension.version';

export function lastReaderMethod(storage, job) {
  if (!JOBS.has(job)) return null;
  try {
    const method = storage.getItem(methodKey(job));
    return method === 'extension' || method === 'bookmark' ? method : null;
  } catch { return null; }
}

// Call only after the receiver has checked the sender and accepted its handoff.
// Existing bookmarks omit via. The version on the wire is always the reader version.
export function recordReaderLaunch(storage, job, message) {
  if (!JOBS.has(job)) return null;
  const via = message.via === undefined ? 'bookmark' : message.via;
  if (via !== 'bookmark' && via !== 'extension') return null;
  try { storage.setItem(methodKey(job), via); } catch { /* private browsing */ }
  if (via === 'bookmark') return { via, ...sawBookmark(storage, message.bookmark) };
  const version = Number.isSafeInteger(message.bookmark) && message.bookmark > 0 ? message.bookmark : null;
  if (version !== null) {
    try { storage.setItem(EXTENSION_VERSION_KEY, String(version)); } catch { /* private browsing */ }
  }
  return { via, version };
}

const SITES = new Map([['source', 'reading or lesson'], ['/grades/ixl', 'IXL'], ['/curriculum/hmh', 'HMH'], ['/grades/optionc', 'OptionC'],
  ['/grades/score-table', 'score report'], ['/create', 'video']]);

export const readerSite = (path) => SITES.get(path) ?? null;

// A marker for the sign-in reminder only. Never carry a ticket, a source URL or a redirect destination.
export function readerAccessQuery(path, hash) {
  if (path === '/create' && readerSourceToken(hash)) return '?reader=source';
  if (!readerSite(path) || (path === '/create' && !readerVideoToken(hash))) return '';
  return '?reader=' + encodeURIComponent(path);
}
