// Persist only terminal outcomes until acknowledged. A failed telemetry request
// must never repeat the teaching action that produced it.
export function pilotOutcomes(storage, key, send) {
  let sending = false;
  function read() {
    try { return JSON.parse(storage.getItem(key) || '{}') || {}; } catch { return {}; }
  }
  function write(entries) {
    if (Object.keys(entries).length) storage.setItem(key,JSON.stringify(entries));
    else storage.removeItem(key);
  }
  async function flush() {
    if (sending) return;
    sending = true;
    const attempted = new Map();
    try {
      for (;;) {
        const next = Object.entries(read()).find(([id,outcome]) => attempted.get(id) !== outcome);
        if (!next) break;
        const [id,outcome] = next;
        attempted.set(id,outcome);
        try { await send(id,outcome); } catch { continue; }
        const pending = read();
        if (pending[id] === outcome) { delete pending[id]; write(pending); }
      }
    } catch { /* Storage can become unavailable between reads. */ }
    finally { sending = false; }
  }
  return {flush, add(id,outcome) {
    try {
      const entries = read();
      entries[id] = entries[id] === 'completed' ? 'completed' : outcome;
      write(entries);
      void flush();
    } catch { void send(id,outcome).catch(()=>{}); }
  }};
}
