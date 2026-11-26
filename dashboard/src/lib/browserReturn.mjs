const KEY = 'lulia.browser.signin';
const uuid = /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i;

export function rememberBrowserReturn(search, store = window.sessionStorage) {
  const query = new URLSearchParams(search);
  const mode = query.get('browser') === '1' ? 'browser' : query.get('report') === 'extension' ? 'report' : null;
  if (mode) {
    const classId = query.get('class'), coaching = query.get('coaching');
    const item = {mode,at:Date.now()};
    if (mode === 'browser' && uuid.test(classId) && uuid.test(coaching)) Object.assign(item,{classId,coaching});
    try { store.setItem(KEY, JSON.stringify(item)); } catch {}
  }
}

export function dashboardReturn(fallback = '/dashboard', store = window.sessionStorage) {
  try {
    const item = JSON.parse(store.getItem(KEY));
    store.removeItem(KEY);
    if (item && Date.now() - item.at >= 0 && Date.now() - item.at < 600000) {
      if (item.mode === 'browser') {
        const query = new URLSearchParams({browser:'1'});
        if (uuid.test(item.classId) && uuid.test(item.coaching)) {
          query.set('class',item.classId); query.set('coaching',item.coaching);
        }
        return '/dashboard?' + query;
      }
      if (item.mode === 'report') return '/dashboard?report=extension';
    }
  } catch {}
  return fallback;
}
