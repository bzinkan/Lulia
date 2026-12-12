import { LULIA_ORIGIN, SCORE_TABLE_PATH, SCORE_TABLE_CLAIM, mapScoreTable, takeScoreTable } from './score-table-data.mjs';

const instructions = 'Open a score table, IXL Score Grid, HMH Ed or OptionC grades page. You can also import a file in Lulia.';
const transfers = new Map();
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

chrome.action.onClicked.addListener(async (tab) => {
  if (!Number.isInteger(tab.id)) return;
  const url = sourcePage(tab.url);
  if (!url) {
    await feedback(tab.id, '?', instructions);
    return;
  }
  try {
    const target = { tabId: tab.id };
    if (vendorPage(url)) {
      const [vendor] = await chrome.scripting.executeScript({ target, files: ['reader.js'], world: 'MAIN' });
      if (vendor && vendor.result !== 'unsupported') {
        await feedback(tab.id, '', 'Run Lulia Reader on this page');
        return;
      }
    }
    const [picker] = await chrome.scripting.executeScript({ target, files: ['score-table.js'], world: 'ISOLATED' });
    if (picker?.result !== 'score-table-ready' || !picker.documentId) {
      await feedback(tab.id, '?', instructions);
      return;
    }
    await chrome.storage.session.set({
      [pickerKey(tab.id)]: { documentId: picker.documentId, origin: url.origin, expires: Date.now() + 30 * 60_000 },
    });
    await feedback(tab.id, '', 'Read a score table');
  } catch {
    await feedback(tab.id, '!', 'Chrome could not run Lulia Reader here. You can import a file in Lulia.');
  }
});

function validLayout(layout) {
  return Number.isInteger(layout?.student) && layout.student >= 0 && layout.student < 80
    && Number.isInteger(layout.score) && layout.score >= 0 && layout.score < 80
    && layout.student !== layout.score && ['points', 'percent'].includes(layout.mode);
}

async function pickerMessage(message, sender) {
  const key = pickerKey(sender.tab.id);
  const source = (await chrome.storage.session.get(key))[key];
  if (!source || source.documentId !== sender.documentId || source.origin !== sender.origin || source.expires <= Date.now()) {
    return { error: 'Click the Lulia Reader icon on the report again.' };
  }
  await trustedStorage;
  const layoutKey = 'score-table-layout:' + sender.origin + ':' + message.fingerprint;
  if (message.type === 'score-table-layout') return { layout: (await chrome.storage.local.get(layoutKey))[layoutKey] };
  if (message.type === 'score-table-forget') {
    await chrome.storage.local.remove(layoutKey);
    return {};
  }

  const mapped = mapScoreTable(message.selection);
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
  if (sender.id !== chrome.runtime.id || sender.frameId !== 0 || !Number.isInteger(sender.tab?.id)
    || !['score-table-layout', 'score-table-forget', 'score-table-review'].includes(message?.type)
    || typeof message.fingerprint !== 'string' || !/^[0-9a-f]{64}$/.test(message.fingerprint)) return false;
  pickerMessage(message, sender).then(reply, () => reply({ error: 'Click Lulia Reader again or import a file in Lulia.' }));
  return true;
});

chrome.runtime.onMessageExternal.addListener((message, sender, reply) => {
  if (message?.type === SCORE_TABLE_CLAIM) reply(takeScoreTable(transfers, message.id, sender, Date.now()));
});

chrome.tabs.onRemoved.addListener((tabId) => {
  chrome.storage.session.remove(pickerKey(tabId)).catch(() => {});
  for (const [id, transfer] of transfers) {
    if (transfer.tabId === tabId) transfers.delete(id);
  }
});
