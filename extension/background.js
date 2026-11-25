import { BYE, HELLO, TAKE, luliaOrigin, takeReading } from './handoff.mjs';

// Lulia's page talks to the extension through externally_connectable, which
// Chrome opens only to the addresses in manifest.json. Each message is
// checked against those addresses again here; a local Lulia is accepted only
// by an unpacked (developer) copy.
async function developerCopy() {
  try {
    return (await chrome.management.getSelf()).installType === 'development';
  } catch {
    return false;
  }
}

function senderOrigin(sender) {
  if (sender.origin) return sender.origin;
  try {
    return new URL(sender.url).origin;
  } catch {
    return '';
  }
}

async function answer(message, sender) {
  const origin = senderOrigin(sender);
  if (!luliaOrigin(origin, await developerCopy())) return { ok: false };
  const tab = sender.tab;
  if (message?.type === HELLO) {
    await chrome.storage.session.set({ lulia: { origin, tabId: tab?.id, windowId: tab?.windowId } });
    await chrome.storage.local.set({ luliaOrigin: origin });
    return { ok: true, version: chrome.runtime.getManifest().version };
  }
  if (message?.type === TAKE) {
    const { pending } = await chrome.storage.session.get('pending');
    const { reading, drop } = takeReading(pending, origin, Date.now());
    if (drop) await chrome.storage.session.remove('pending');
    return { ok: true, reading };
  }
  if (message?.type === BYE) {
    const { lulia } = await chrome.storage.session.get('lulia');
    if (lulia && lulia.tabId === tab?.id) await chrome.storage.session.remove('lulia');
    return { ok: true };
  }
  return { ok: false };
}

chrome.runtime.onMessageExternal.addListener((message, sender, reply) => {
  answer(message, sender).then(reply, () => reply({ ok: false }));
  return true;
});
