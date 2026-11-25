import {
  READING_KIND, READING_VERSION, deliveryOrigin, hostProvider,
} from './handoff.mjs';
import { readReportPage } from './reportPage.mjs';

const NAMES = { ixl: 'IXL', quill: 'Quill', brainpop: 'BrainPOP' };
const title = document.getElementById('title');
const detail = document.getElementById('detail');

function show(heading, text = '', tone = 'note') {
  title.textContent = heading;
  detail.textContent = text;
  document.body.dataset.tone = tone;
}

async function developerCopy() {
  try {
    return (await chrome.management.getSelf()).installType === 'development';
  } catch {
    return false;
  }
}

// Opening this popup is the teacher's click, which is what lets Chrome give
// the extension this one tab (activeTab). It reads the tab once and stops.
async function sendThisTab() {
  const dev = await developerCopy();
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const provider = hostProvider(tab?.url, dev);
  if (!tab?.id || !provider) {
    show('Open a report first', 'Open your IXL, Quill or BrainPOP class report in this tab, then click Lulia again. Lulia reads nothing on other pages.');
    return;
  }
  show('Reading this report…', NAMES[provider]);
  let page;
  try {
    const [result] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: readReportPage });
    page = result?.result;
  } catch {
    show('Lulia could not read this tab', 'Reload the report and try again.', 'problem');
    return;
  }
  if (!page?.table) {
    show('No results table here', `Open the ${NAMES[provider]} report with the class table showing (for IXL, the Score Grid), then click Lulia again.`, 'problem');
    return;
  }

  const now = Date.now();
  const reading = {
    kind: READING_KIND,
    version: READING_VERSION,
    provider,
    host: new URL(tab.url).hostname,
    ...page,
    readAt: now,
  };
  const { lulia: registered } = await chrome.storage.session.get('lulia');
  const { luliaOrigin: remembered } = await chrome.storage.local.get('luliaOrigin');
  const origin = deliveryOrigin(registered, remembered, dev);
  // Held in memory only (storage.session is never written to disk) until the
  // Lulia page collects it, at most ten minutes. It never goes to a server.
  await chrome.storage.session.set({ pending: { reading, origin, at: now } });

  const rows = page.table.rows.length;
  show('Sent to Lulia', `${NAMES[provider]}: a table of ${rows} row${rows === 1 ? '' : 's'}. Check the class and dates in Share a Report before you use it.`, 'done');
  if (registered?.origin === origin && Number.isInteger(registered.tabId)) {
    try {
      await chrome.tabs.update(registered.tabId, { active: true });
      if (Number.isInteger(registered.windowId)) await chrome.windows.update(registered.windowId, { focused: true });
      return;
    } catch {
      // That Lulia tab is gone; open a new one.
    }
  }
  await chrome.tabs.create({ url: origin + '/dashboard?report=extension', index: tab.index + 1 });
}

sendThisTab().catch(() => show('Something went wrong', 'Close this and click Lulia again.', 'problem'));
