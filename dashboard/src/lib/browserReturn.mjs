const KEY = 'lulia.browser.signin';
const uuid = /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i;

export function rememberBrowserReturn(search, store = window.sessionStorage) {
  const query = new URLSearchParams(search);
  if (query.get('browser') === '1') {
    const classId = query.get('class'), coaching = query.get('coaching');
    const item = {mode:'browser',at:Date.now()};
    if (uuid.test(classId) && uuid.test(coaching)) Object.assign(item,{classId,coaching});
    try { store.setItem(KEY, JSON.stringify(item)); } catch {}
  }
}

// Keep only the fixed guide route. No query, hash or school context crosses sign-in.
export function rememberReaderGuide(store) {
  try {
    (store ?? window.sessionStorage).setItem(KEY, JSON.stringify({mode:'reader-guide', at:Date.now()}));
  } catch {}
}

export function dashboardReturn(fallback = '/dashboard', store = window.sessionStorage) {
  try {
    const item = JSON.parse(store.getItem(KEY));
    store.removeItem(KEY);
    if (item && Date.now() - item.at >= 0 && Date.now() - item.at < 600000) {
      if (item.mode === 'reader-guide') return '/chrome-extension';
      if (item.mode === 'browser') {
        const query = new URLSearchParams({browser:'1'});
        if (uuid.test(item.classId) && uuid.test(item.coaching)) {
          query.set('class',item.classId); query.set('coaching',item.coaching);
        }
        return '/dashboard?' + query;
      }
    }
  } catch {}
  return fallback;
}

// Reader checks the sending document, so a client-side route change from
// sign-in or onboarding cannot establish the guide's identity in Chrome.
export function returnToDashboard(router, fallback, { replace = false } = {}) {
  const href = dashboardReturn(fallback);
  if (href === '/chrome-extension') {
    if (replace) window.location.replace(href);
    else window.location.assign(href);
  } else if (replace) router.replace(href);
  else router.push(href);
}
