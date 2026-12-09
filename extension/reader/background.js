const instructions = 'Open your IXL Score Grid, HMH Ed or Student eBook, or OptionC grades page, then click Lulia Reader.';

function supportedSite(address) {
  try {
    const url = new URL(address);
    return url.protocol === 'https:' && !url.port && (
      /(^|\.)ixl\.com$/.test(url.hostname) || /^(www\.)?hmhco\.com$/.test(url.hostname) ||
      /(^|\.)optionc\.com$/.test(url.hostname)
    );
  } catch {
    return false;
  }
}

async function feedback(tabId, text, title) {
  // The teacher may close the tab while the script is running.
  await Promise.allSettled([
    chrome.action.setBadgeText({tabId, text}),
    chrome.action.setTitle({tabId, title}),
  ]);
}

chrome.action.onClicked.addListener(async (tab) => {
  if (!Number.isInteger(tab.id)) return;
  if (!supportedSite(tab.url)) {
    await feedback(tab.id, '?', instructions);
    return;
  }
  try {
    const [injection] = await chrome.scripting.executeScript({
      target: {tabId: tab.id}, files: ['reader.js'], world: 'MAIN',
    });
    if (!injection || injection.result === 'unsupported') {
      await feedback(tab.id, '?', instructions);
      return;
    }
    await feedback(tab.id, '', 'Run Lulia Reader on this page');
  } catch {
    await feedback(tab.id, '!', 'Chrome could not run Lulia Reader here. Open the supported page and try again.');
  }
});
