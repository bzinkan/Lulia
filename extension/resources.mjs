// Chrome injects these self-contained functions only into the toolbar-attached document.
// Candidate URLs and selected passages stay in the extension until the teacher reviews them.
export function searchResourcePage(origin, rawQuery, requested = {}, fingerprint) {
  if (fingerprint && !globalThis.__luliaSchoolSafety?.isCurrent(fingerprint)) return {safetyChanged:true};
  if (location.origin !== origin) return {error:'The attached tab changed. Click the Lulia icon on the resource again.'};
  const query = String(rawQuery || '').trim().slice(0, 160);
  if (!query) return {error:'Enter a topic to find.'};
  const words = query.toLocaleLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
  const scope = document.querySelector('main, [role="main"], #region-main') || document.body;
  const candidates = [];
  const seen = new Set();
  for (const link of scope.querySelectorAll('a[href]')) {
    if (!link.getClientRects().length || link.hasAttribute('download')) continue;
    let url;
    try { url = new URL(link.href, location.href); } catch { continue; }
    if (fingerprint && !globalThis.__luliaSchoolSafety?.permitsURL(url.href)) continue;
    if (url.origin !== origin || url.username || url.password || url.href.split('#')[0] === location.href.split('#')[0]) continue;
    // Exclude account, submission, roster and state-changing endpoints. Ordinary resource links
    // may carry non-sensitive numeric resource IDs (e.g. Moodle /mod/page/view.php?id=14).
    if (/delete|logout|signin|enrol|session|sesskey|token|gradebook|participant|submission|\/user\/|(?:[?&]|\/)(?:edit|action|assign|update|remove|confirm|attempt)(?:[=&/.?]|$)/i.test(url.href)) continue;
    const title = (link.innerText || link.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 160);
    if (!title || seen.has(url.href)) continue;
    const score = words.reduce((sum, word) => sum + Number(title.toLocaleLowerCase().includes(word)), 0);
    if (score) { seen.add(url.href); candidates.push({title, url:url.href, score}); }
  }
  candidates.sort((a,b) => b.score - a.score);
  if (candidates.length && !Object.keys(requested).length) {
    const matches = candidates.slice(0, 8).map(({title,url}) => ({title,url}));
    return {matches, unique:matches.length === 1 && candidates[0].score === words.length};
  }

  // A real site search is a same-origin GET form with a named search field. Never submit or
  // serialize unrelated form fields. Offer this navigation to the teacher as a local result.
  for (const field of document.querySelectorAll('input[type=search], input[name=q], input[name=query], input[name=search]')) {
    const form = field.form;
    if (!form || form.method.toLowerCase() !== 'get' || !field.name || !field.getClientRects().length) continue;
    const url = new URL(form.action || location.href, location.href);
    if (fingerprint && !globalThis.__luliaSchoolSafety?.permitsURL(url.href)) continue;
    if (url.origin !== origin || url.username || url.password || !/search|query|find/i.test(url.pathname + ' ' + form.getAttribute('role') + ' ' + field.type + ' ' + field.name)) continue;
    const inputs = [...form.elements].filter(el => el !== field && el.name && !el.disabled && el.type !== 'submit');
    // Carry ordinary instructional filters only. Rosters, accounts, authentication values
    // and unidentified fields must never be copied into a new navigation.
    const choices = inputs.filter(el => el.tagName === 'SELECT' && /^(?:grade|subject|level|resource_?type)$/i.test(el.name));
    const hidden = inputs.filter(el => !choices.includes(el));
    if (hidden.some(el => el.type !== 'hidden' || !/^(?:id|courseid|contextid|areaids\[\])$/.test(el.name) || !/^[\w-]{1,40}$/.test(el.value))) continue;
    const filters = choices.map(el => ({name:el.name, options:[...el.options].filter(o => !o.disabled)
      .map(o => ({label:o.text.trim().slice(0,64), value:o.value})).filter(o => o.label && o.value.length <= 64).slice(0,40), value:el.value}));
    if (Object.keys(requested).some(name => !filters.some(f => f.name === name && f.options.some(o => o.value === requested[name])))) {
      return {error:'The search filters changed on the page. Find the resource again.'};
    }
    url.search = '';
    for (const other of hidden) url.searchParams.append(other.name, other.value);
    for (const filter of filters) url.searchParams.set(filter.name, requested[filter.name] ?? filter.value);
    url.searchParams.set(field.name, query);
    return {matches:[{title:'Search this site for “' + query + '”', url:url.href, search:true}],
      filters, unique:!filters.length || Object.keys(requested).length > 0};
  }
  return {matches:[]};
}

export function reviewResourcePage(origin, fingerprint) {
  if (location.origin !== origin) return {error:'The attached tab changed. Click the Lulia icon on the resource again.'};
  if (fingerprint && !globalThis.__luliaSchoolSafety?.isCurrent(fingerprint)) return {safetyChanged:true};
  const scope = document.querySelector('main, [role="main"], #region-main');
  const selection = window.getSelection();
  const sensitive = 'form, table, [role=grid], [role=table], [contenteditable], input, textarea, [hidden]';
  let excerpt = '';
  if (selection?.rangeCount && !selection.isCollapsed) {
    const range = selection.getRangeAt(0);
    const start = range.startContainer.nodeType === 1 ? range.startContainer : range.startContainer.parentElement;
    const end = range.endContainer.nodeType === 1 ? range.endContainer : range.endContainer.parentElement;
    const selected = range.cloneContents();
    if (start?.closest(sensitive) || end?.closest(sensitive) || selected.querySelector(sensitive)) {
      return {error:'Select an instructional passage outside forms, tables and student records.'};
    }
    excerpt = selection.toString().trim().slice(0, 1600);
  }
  if (!excerpt && scope) {
    const firstPassage = [...scope.querySelectorAll('article p, [role="article"] p, .generalbox p, p')]
      .find(p => p.getClientRects().length && !p.closest(sensitive) && !p.querySelector(sensitive) && p.innerText.trim().length >= 25);
    excerpt = firstPassage?.innerText.trim().slice(0,1600) || '';
  }
  const heading = scope?.querySelector('h1') || document.querySelector('#page-header h1, header h1, h1');
  return {title:(heading?.innerText || document.title || '').trim().slice(0,160), excerpt};
}
