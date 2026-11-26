// What Lulia for Chrome agrees with the Lulia page. The dashboard keeps its own
// copy in dashboard/src/components/report-share/extensionReading.mjs, and
// dashboard/tests/extensionReading.test.mjs checks that the two agree.

export const READING_KIND = 'lulia-report-reading';
export const READING_VERSION = 1;
// A fictional report document may be requested for this long before its panel opens.
export const HOLD_MS = 10 * 60 * 1000;

export const LULIA_ORIGIN = 'https://lulialessonlab.com';
// Only an unpacked (developer) copy talks to a local Lulia, on any port, so a
// worktree's dashboard works beside the main one. The store copy drops
// localhost from manifest.json altogether (scripts/build-store.mjs).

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

// Recognize a report provider by hostname, including local fictional report pages
// in an unpacked copy. The browser bridge independently gates operations by mode.
export function hostProvider(url, dev = false) {
  const address = parse(url);
  if (!address) return null;
  if (address.protocol === 'https:') {
    const host = normalizedHost(address.hostname);
    const match = PROVIDER_HOSTS.find(([, domain]) => host === domain || host.endsWith('.' + domain));
    if (match) return match[0];
  }
  if (!dev) return null;
  const local = address.protocol === 'file:' || (address.protocol === 'http:' && DEV_HOSTS.has(normalizedHost(address.hostname)));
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
  const address = parse(origin);
  if (!address || address.origin !== origin || address.username || address.password) return false;
  const host = normalizedHost(address.hostname);
  return (address.protocol === 'https:' && host === 'lulialessonlab.com' && !address.port)
    || (dev && address.protocol === 'http:' && host === 'localhost');
}

export const normalizedHost = name => name.toLowerCase().replace(/\.+$/, '');

export function fixtureExpired(at, now) {
  return !Number.isFinite(at) || now - at >= HOLD_MS || now < at;
}
