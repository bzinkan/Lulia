'use client';

import { useEffect, useRef, useState } from 'react';
import { BYE, HELLO, TAKE } from './extensionReading.mjs';

// Talks to Lulia for Chrome while Share a Report is open. Chrome gives this
// page chrome.runtime.sendMessage only because the extension lists Lulia's
// address in externally_connectable, and a reply can come only from the
// extension ID asked. There is no window.postMessage listener to imitate.
// A reading is collected when this tab is shown or focused, and checked for
// every 1.5 seconds while the panel is open and visible (a Lulia window that
// was already showing beside the report), so the teacher's click on the
// report tab is all it takes. The panel's own review does the rest.
export function useLuliaForChrome(extensionIds, onReading) {
  const [ready, setReady] = useState(false);
  const receive = useRef(onReading);
  receive.current = onReading;
  const key = extensionIds.join(',');

  useEffect(() => {
    const runtime = globalThis.chrome?.runtime;
    if (!key || typeof runtime?.sendMessage !== 'function') return undefined;
    let active = true;
    let connected = null;
    let taking = false;
    let timer = null;

    function send(id, message) {
      return new Promise((resolve) => {
        try {
          runtime.sendMessage(id, message, (reply) => {
            void runtime.lastError;
            resolve(reply ?? null);
          });
        } catch {
          resolve(null);
        }
      });
    }

    async function take() {
      if (!connected || taking || document.visibilityState !== 'visible') return;
      taking = true;
      const reply = await send(connected, { type: TAKE });
      taking = false;
      if (active && reply?.ok && reply.reading) receive.current(reply.reading);
    }

    function goodbye() {
      if (connected) void send(connected, { type: BYE });
    }

    (async () => {
      for (const id of key.split(',')) {
        const reply = await send(id, { type: HELLO });
        if (!active) return;
        if (reply?.ok) {
          connected = id;
          setReady(true);
          timer = setInterval(() => { void take(); }, 1500);
          await take();
          return;
        }
      }
    })();

    const onShown = () => { void take(); };
    document.addEventListener('visibilitychange', onShown);
    window.addEventListener('focus', onShown);
    window.addEventListener('pagehide', goodbye);
    return () => {
      active = false;
      clearInterval(timer);
      goodbye();
      setReady(false);
      document.removeEventListener('visibilitychange', onShown);
      window.removeEventListener('focus', onShown);
      window.removeEventListener('pagehide', goodbye);
    };
  }, [key]);

  return ready;
}
