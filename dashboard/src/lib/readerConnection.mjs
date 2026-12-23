import { LULIA_ORIGIN, READER_STORE_ID } from './scoreTableImport.mjs';

// False means unconfirmed. Older copies of Reader can still perform transfers.
export async function checkReaderConnection() {
  if (typeof window === 'undefined' || window.top !== window
      || window.location.href.split('#', 1)[0] !== LULIA_ORIGIN + '/chrome-extension') return false;
  const runtime = window.chrome?.runtime;
  if (!runtime?.sendMessage) return false;

  return new Promise(resolve => {
    const timer = setTimeout(() => resolve(false), 1500);
    try {
      runtime.sendMessage(READER_STORE_ID, { type: 'reader-ready' }, reply => {
        clearTimeout(timer);
        resolve(!runtime.lastError && reply === true);
      });
    } catch {
      clearTimeout(timer);
      resolve(false);
    }
  });
}
