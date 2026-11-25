// What Lulia for Chrome agrees with the Lulia page. The dashboard keeps its own
// copy in dashboard/src/components/report-share/extensionReading.mjs, and
// dashboard/tests/extensionReading.test.mjs checks that the two agree.

export const READING_KIND = 'lulia-report-reading';
export const READING_VERSION = 1;
export const HELLO = 'lulia.hello';
export const TAKE = 'lulia.take';
export const BYE = 'lulia.bye';

// A reading waits at most this long for the Lulia page to collect it.
export const HOLD_MS = 10 * 60 * 1000;

export const LULIA_ORIGIN = 'https://lulialessonlab.com';
// Only an unpacked (developer) copy talks to a local Lulia, on any port, so a
// worktree's dashboard works beside the main one. The store copy drops
// localhost from manifest.json altogether (scripts/build-store.mjs).
const DEV_LULIA_ORIGIN = /^http:\/\/localhost(?::\d{1,5})?$/;

const PROVIDER_HOSTS = [
  ['ixl', 'ixl.com'],
  ['quill', 'quill.org'],
  ['brainpop', 'brainpop.com'],
];
const DEV_HOSTS = new Set(['localhost', '127.0.0.1']);

function parse(url) {
  try {
    return new URL(url);
  } catch {
    return null;
  }
}

// The provider a tab belongs to, from its address alone. Any other page is
// never read. An unpacked copy also reads local test pages (a served fixture
// or a saved page) whose address or file name names the provider.
export function hostProvider(url, dev = false) {
  const address = parse(url);
  if (!address) return null;
  if (address.protocol === 'https:') {
    const host = address.hostname.toLowerCase();
    const match = PROVIDER_HOSTS.find(([, domain]) => host === domain || host.endsWith('.' + domain));
    if (match) return match[0];
  }
  if (!dev) return null;
  const local = address.protocol === 'file:' || (address.protocol === 'http:' && DEV_HOSTS.has(address.hostname));
  if (!local) return null;
  let path = address.pathname;
  try {
    path = decodeURIComponent(path);
  } catch {
    // Keep the address as written.
  }
  path = path.toLowerCase();
  return PROVIDER_HOSTS.find(([id]) => path.includes(id))?.[0] ?? null;
}

export function luliaOrigin(origin, dev = false) {
  return origin === LULIA_ORIGIN || (dev && typeof origin === 'string' && DEV_LULIA_ORIGIN.test(origin));
}

// Where a new reading goes: the Lulia page that said hello, else the last
// Lulia address that did, else production.
export function deliveryOrigin(registered, remembered, dev = false) {
  if (luliaOrigin(registered?.origin, dev)) return registered.origin;
  if (luliaOrigin(remembered, dev)) return remembered;
  return LULIA_ORIGIN;
}

// A held reading is handed over once, only to the Lulia address it was sent
// to, and only while it is fresh.
export function takeReading(pending, origin, now) {
  if (!pending?.reading || pending.origin !== origin) return { reading: null, drop: Boolean(pending) && expired(pending, now) };
  if (expired(pending, now)) return { reading: null, drop: true };
  return { reading: pending.reading, drop: true };
}

function expired(pending, now) {
  return !Number.isFinite(pending?.at) || now - pending.at > HOLD_MS || now < pending.at;
}
