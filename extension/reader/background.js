import {classPreference, pruneClassPreferences} from './optioncMatches.mjs';
import { LULIA_ORIGIN, SCORE_TABLE_PATH, SCORE_TABLE_CLAIM, mapScoreTable, takeScoreTable } from './scoreTableImport.mjs';
import { READER_SOURCE_CLAIM, cleanReaderSource, readerSourceToken } from './readerSourceTransfer.mjs';
import { READER_VIDEO_CLAIM, readerVideoToken, cleanReaderVideo } from './reader-video-data.mjs';

const instructions = 'Open a video, article, PDF, lesson, score report, IXL Score Grid, HMH Ed or OptionC grades page.';
const transfers = new Map();
const fillKey = tabId => 'optionc-fill:' + tabId;
const pickerKey = (tabId) => 'score-table-picker:' + tabId;
const trustedStorage = chrome.storage.local.setAccessLevel({ accessLevel: 'TRUSTED_CONTEXTS' });

function sourcePage(address) {
  try {
    const url = new URL(address);
    return url.protocol === 'https:' && !/(^|\.)lulialessonlab\.com$/i.test(url.hostname) ? url : null;
  } catch {
    return null;
  }
}

function vendorPage(url) {
  return !url.port && (
    /(^|\.)ixl\.com$/.test(url.hostname) || /^(www\.)?hmhco\.com$/.test(url.hostname)
    || /(^|\.)optionc\.com$/.test(url.hostname)
  );
}

async function feedback(tabId, text, title) {
  await Promise.allSettled([
    chrome.action.setBadgeText({ tabId, text }),
    chrome.action.setTitle({ tabId, title }),
  ]);
}

async function showScorePicker(tabId, origin, documentId, action) {
  const url = sourcePage(origin);
  if (!url || vendorPage(url) || !documentId) return { error: instructions };
  // Recognition asks for the saved layout during injection. Scope it to this
  // document before starting, and revoke immediately if startup fails.
  const key = pickerKey(tabId);
  await chrome.storage.session.set({
    [key]: { documentId, origin, action: action || 'import_scores', expires: Date.now() + 30 * 60_000 },
  });
  try {
    const target = { tabId, documentIds: [documentId] };
    const [picker] = await chrome.scripting.executeScript({ target, files: ['score-table.js'], world: 'ISOLATED' });
    if (picker?.result === 'score-table-ready' && picker.documentId === documentId) {
      await feedback(tabId, '', 'Review student scores');
      return {};
    }
  } catch { /* The page may have closed or navigated. */ }
  await chrome.storage.session.remove(key);
  return { error: 'Open a report showing student names and scores, or import its file in Lulia.' };
}

const videoPicker = (tabId) => 'video-picker:' + tabId;
const videoKey = (tabId) => 'video-transfer:' + tabId;
const busy = new Set();

// MV3 can suspend the worker before its five-minute timers fire. Discard
// unclaimed instructional payloads on wake and on subsequent toolbar activity.
// Expiry is checked again at redemption even if this housekeeping call fails.
async function discardExpiredTransfers() {
  const entries = await chrome.storage.session.get(null);
  const now = Date.now();
  const expired = Object.keys(entries).filter(key => /^(?:video-transfer|optionc-fill):\d+$/.test(key)
    && !(entries[key]?.expires > now));
  if (expired.length) await chrome.storage.session.remove(expired);
}
discardExpiredTransfers().catch(() => {});
trustedStorage.then(() => pruneClassPreferences(chrome.storage.local, Date.now())).catch(() => {});

chrome.action.onClicked.addListener(async (tab) => {
  await discardExpiredTransfers().catch(() => {});
  if (!Number.isInteger(tab.id)) return;
  const url = sourcePage(tab.url);
  if (!url) return openManual(tab, tab.url?.startsWith('file:') ? 'pdf' : '');
  try {
    const target = { tabId: tab.id };
    const [picker] = await chrome.scripting.executeScript({ target, files: ['video-picker.js'], world: 'ISOLATED' });
    if (picker?.result === 'video-ready' && picker.documentId) {
      await chrome.storage.session.set({
        [videoPicker(tab.id)]: { documentId: picker.documentId, origin: url.origin, expires: Date.now() + 10 * 60_000 },
      });
      await feedback(tab.id, '', 'Choose a classroom activity');
      return;
    }
  } catch { /* A viewer, a school rule or a page of Chrome's own can keep the panel out. */ }
  // No panel on the page is never permission to read another table or run a vendor script.
  await openManual(tab, /\.pdf$/i.test(url.pathname) ? 'pdf' : 'blocked');
});

const manualPage = () => chrome.runtime.getURL('manual.html');
// The address can carry which choice was opened first. The page is the same one.
const isManual = address => typeof address === 'string' && address.split('#')[0] === manualPage();

// Reader's own page, for a tab where the panel can't appear. It holds the same choices and nothing from that tab.
async function openManual(tab, first) {
  try {
    if (isManual(tab.url)) await chrome.tabs.reload(tab.id);
    else await chrome.tabs.create({ url: manualPage() + (first ? '#' + first : ''), active: true });
    await feedback(tab.id, '', 'Choose a classroom activity');
  } catch {
    await feedback(tab.id, '!', 'Chrome could not open Reader here. Try the original page or import a file in Lulia.');
  }
}

async function vendorAction(action, sender) {
  const url = sourcePage(sender.url);
  if (!url || !vendorPage(url) || url.origin !== sender.origin) return { error: instructions };
  const valid = /(^|\.)ixl\.com$/.test(url.hostname) ? ['import_scores', 'support', 'reteach']
    : /(^|\.)optionc\.com$/.test(url.hostname) ? ['fill_grades', 'import_grades'] : ['hmh'];
  if (!valid.includes(action)) return { error: instructions };
  const file = action === 'hmh' ? 'reader.js' : 'reader-' + action + '.js';
  const fill = action === 'fill_grades';
  if (fill) {
    await chrome.storage.session.set({[fillKey(sender.tab.id)]: {
      documentId:sender.documentId, origin:sender.origin, expires:Date.now() + 10 * 60_000,
    }}).catch(() => {});
  }
  const [response] = await chrome.scripting.executeScript({
    target: { tabId: sender.tab.id, documentIds: [sender.documentId] }, files: [file], world: fill ? 'ISOLATED' : 'MAIN',
  });
  if (response && response.result !== 'unsupported') return {};
  return { error: action === 'import_grades'
    ? 'In OptionC, choose All Assignments and one class, click Go, then wait for scores. You can also export to Excel and choose the file in Lulia.'
    : 'Check the school page and try again.' };
}

// The student report picker and video picker have distinct document grants and destinations.
async function videoMessage(message, sender) {
  const key = videoPicker(sender.tab.id);
  const error = { error: 'Reopen Lulia Reader on the page to try again.' };
  if (busy.has(key)) return error;
  busy.add(key);
  try {
    const session = chrome.storage.session;
    const source = (await session.get(key))[key];
    const manual = message.type === 'reader-source-select' && isManual(sender.url);
    if (!manual && (!source || source.documentId !== sender.documentId || source.origin !== sender.origin
        || source.expires <= Date.now())) return error;
    if (message.type === 'reader-vendor') {
      const result = await vendorAction(message.action, sender);
      if (!result.error) await session.remove(key);
      return result;
    }
    if (message.type === 'reader-video-scores') {
      if (message.action && !['import_scores', 'support', 'reteach'].includes(message.action)) return error;
      const result = await showScorePicker(sender.tab.id, source.origin, source.documentId, message.action);
      if (!result.error) await session.remove(key);
      return result;
    }
    const reading = message.type === 'reader-source-select';
    const selection = reading ? cleanReaderSource(message.selection) : cleanReaderVideo(message.selection);
    if (reading && !selection) return { error: 'Check for private information or links. Select a shorter passage and try again.' };
    if (manual && selection.blocks.length) return error;
    if (!selection) return { error: 'Choose a different video or use your own topic in Create.' };
    const tab = await chrome.tabs.create({ url: 'about:blank', active: false });
    const destination = videoKey(tab.id);
    const id = crypto.randomUUID();
    const lifetime = 5 * 60_000;
    try {
      // Keep only in memory across MV3 worker restarts while the teacher signs in.
      await session.set({ [destination]: { id, selection, reading, expires: Date.now() + lifetime } });
      await chrome.tabs.update(tab.id, { url: LULIA_ORIGIN + '/create#reader-' + (reading ? 'source' : 'video') + '=' + id, active: true });
    } catch {
      await session.remove(destination);
      await chrome.tabs.remove(tab.id).catch(() => {});
      return { error: 'Could not open Lulia. Try again.' };
    }
    await session.remove(key);
    setTimeout(() => session.remove(destination).catch(() => {}), lifetime);
    return {};
  } finally {
    busy.delete(key);
  }
}

async function claimReader(id, sender, reading) {
  const token = reading ? readerSourceToken : readerVideoToken;
  if (sender.origin !== LULIA_ORIGIN || sender.frameId !== 0 || !Number.isInteger(sender.tab?.id)
      || typeof id !== 'string' || token((reading ? '#reader-source=' : '#reader-video=') + id) !== id) return null;
  const url = new URL(sender.url);
  if (url.origin !== LULIA_ORIGIN || url.pathname !== '/create' || url.search
      || (url.hash && token(url.hash) !== id)) return null;
  const key = videoKey(sender.tab.id);
  if (busy.has(key)) return null;
  busy.add(key);
  try {
    const session = chrome.storage.session;
    const entry = (await session.get(key))[key];
    if (!entry || entry.id !== id || Boolean(entry.reading) !== reading) return null;
    await session.remove(key);
    if (entry.expires <= Date.now()) return null;
    return reading ? cleanReaderSource(entry.selection) : cleanReaderVideo(entry.selection);
  } finally {
    busy.delete(key);
  }
}

function validLayout(layout) {
  return Number.isInteger(layout?.student) && layout.student >= 0 && layout.student < 80
    && Number.isInteger(layout.score) && layout.score >= 0 && layout.score < 80
    && layout.student !== layout.score && ['points', 'percent'].includes(layout.mode);
}

async function pickerMessage(message, sender) {
  const key = pickerKey(sender.tab.id);
  const source = (await chrome.storage.session.get(key))[key];
  const url = sourcePage(sender.origin);
  if (!url || vendorPage(url) || !source || source.documentId !== sender.documentId
      || source.origin !== sender.origin || source.expires <= Date.now()) {
    return { error: 'Click the Lulia Reader icon on the report again.' };
  }
  await trustedStorage;
  const layoutKey = 'score-table-layout:' + sender.origin + ':' + message.fingerprint;
  if (message.type === 'score-table-layout') return { layout: (await chrome.storage.local.get(layoutKey))[layoutKey] };
  if (message.type === 'score-table-forget') {
    await chrome.storage.local.remove(layoutKey);
    return {};
  }

  const mapped = mapScoreTable({ ...message.selection, action: source.action || 'import_scores' });
  if (mapped.error) return mapped;
  if (message.remember && validLayout(message.layout)) {
    const { student, score, mode } = message.layout;
    await chrome.storage.local.set({ [layoutKey]: { student, score, mode } });
  }
  const tab = await chrome.tabs.create({ url: 'about:blank', active: false });
  const id = crypto.randomUUID();
  // Volatile transfer. The destination must claim it in this specific tab after signing in.
  const lifetime = 60_000;
  transfers.set(id, { tabId: tab.id, expires: Date.now() + lifetime, report: mapped.report });
  setTimeout(() => transfers.delete(id), lifetime);
  try {
    await chrome.tabs.update(tab.id, { url: LULIA_ORIGIN + SCORE_TABLE_PATH + '#' + id, active: true });
    return {};
  } catch {
    transfers.delete(id);
    return { error: 'Lulia could not open. Try again or import a file in Lulia.' };
  }
}

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.id !== chrome.runtime.id || sender.frameId !== 0 || !Number.isInteger(sender.tab?.id)) return false;
  if (message?.type === 'optionc-class') {
    trustedStorage.then(() => classPreference(chrome.storage, message, sender, Date.now()))
      .then(reply, () => reply('unavailable'));
    return true;
  }
  if (['reader-video-select', 'reader-video-scores', 'reader-source-select', 'reader-vendor'].includes(message?.type)) {
    discardExpiredTransfers().catch(() => {});
    videoMessage(message, sender).then(reply, () => reply({ error: 'Reopen Lulia Reader on the page to try again.' }));
    return true;
  }
  if (!['score-table-layout', 'score-table-forget', 'score-table-review'].includes(message?.type)
    || typeof message.fingerprint !== 'string' || !/^[0-9a-f]{64}$/.test(message.fingerprint)) return false;
  pickerMessage(message, sender).then(reply, () => reply({ error: 'Click Lulia Reader again or import a file in Lulia.' }));
  return true;
});

chrome.runtime.onMessageExternal.addListener((message, sender, reply) => {
  // A connection check is independent of all toolbar grants and transfers.
  if (message?.type === 'reader-ready') {
    if (Object.keys(message).length === 1 && sender.id == null && sender.frameId === 0
        && Number.isInteger(sender.tab?.id) && sender.tab.id >= 0 && sender.origin === LULIA_ORIGIN
        && typeof sender.url === 'string' && sender.url.split('#', 1)[0] === LULIA_ORIGIN + '/chrome-extension') {
      reply(true);
    }
    return false;
  }
  if (message?.type === READER_VIDEO_CLAIM || message?.type === READER_SOURCE_CLAIM) {
    claimReader(message.id, sender, message.type === READER_SOURCE_CLAIM).then(reply, () => reply(null));
    return true;
  }
  if (message?.type === SCORE_TABLE_CLAIM) reply(takeScoreTable(transfers, message.id, sender, Date.now()));
});

chrome.tabs.onUpdated?.addListener((tabId, change) => {
  if (change.status === 'loading' || change.url) chrome.storage.session.remove([fillKey(tabId), pickerKey(tabId), videoPicker(tabId)]).catch(() => {});
});

chrome.tabs.onRemoved.addListener((tabId) => {
  chrome.storage.session.remove([fillKey(tabId), pickerKey(tabId), videoPicker(tabId), videoKey(tabId)]).catch(() => {});
  for (const [id, transfer] of transfers) {
    if (transfer.tabId === tabId) transfers.delete(id);
  }
});
