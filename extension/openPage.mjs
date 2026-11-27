// The real-page view for public teaching sites. chrome.scripting serializes this
// one function into the attached tab's isolated world, so everything it uses is
// inside it. Where agentPage hands the planner a few stock captions, this reads
// the page as a person sees it: the real names of links and buttons, the headings
// and the text. It also does what a person does: clicks any visible control,
// types into a search box, chooses from a list, scrolls and goes back.
//
// What keeps that safe:
//   * It declines, and reads nothing, on a page that looks like student records
//     (a roster table, record attributes, a roster address). The caller then
//     falls back to the caption-only view. The server checks the teacher's own
//     roster names again before any model sees the text.
//   * A change is guarded at the control, not by words in an address. Following a
//     link is reading. A control that could change something (a button named for
//     a write, anything in a form that posts, a sign-in, a download) is never
//     offered here; reviewed writes stay with sitePage and the teacher's approval.
//   * It only types into search boxes, and never reads what is typed elsewhere.
export async function openPage(origin, mode, data = {}, fingerprint) {
  const safe = globalThis.__luliaSchoolSafety;
  if (fingerprint && !safe?.isCurrent(fingerprint)) return {safetyChanged: true};
  const declined = (reason) => (mode === 'act' ? {stale: true} : {open: false, reason});
  const clean = (value) => String(value ?? '').replace(/\s+/g, ' ').trim();
  const host = location.hostname.toLowerCase().replace(/\.$/, '');
  const dedicated = /(?:^|\.)(?:ixl\.(?:com|ca|co\.uk|com\.au|co\.nz|ie)|quill\.org|classdojo\.com|optionc\.com|youtube\.com|youtube-nocookie\.com|youtu\.be|lulialessonlab\.com)$/;
  const records = Array.isArray(data.closedHosts) ? data.closedHosts : [];
  if (!data.sessionId || !data.revision || !['observe', 'act'].includes(mode) || window !== window.top ||
      location.origin !== origin || dedicated.test(host) || records.some((domain) => host === domain || host.endsWith('.' + domain)) ||
      (location.protocol !== 'https:' && !(location.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(location.hostname))) ||
      document.visibilityState !== 'visible') return declined('unavailable');

  const HIDDEN = '[hidden],[inert],[aria-hidden=true]';
  const PRIVATE = '[data-private],[data-student-id],[data-learner-id],[data-user-id],[contenteditable=""],[contenteditable=true]';
  const OURS = '#lulia-site-work-indicator,[data-lulia-indicator]';
  const MAX_CONTROLS = 150;
  const MAX_TEXT = 6000;
  const view = {w: document.documentElement.clientWidth || innerWidth, h: document.documentElement.clientHeight || innerHeight};
  const shown = (el) => el.isConnected && !el.closest(HIDDEN) && el.getClientRects().length > 0 &&
    (!el.checkVisibility || el.checkVisibility({visibilityProperty: true, opacityProperty: true}));
  const onScreen = (el) => {
    const r = el.getBoundingClientRect();
    return r.bottom > 0 && r.top < view.h && r.right > 0 && r.left < view.w && r.width > 1 && r.height > 1;
  };

  // A page of student records is never read here.
  function recordsPage() {
    let route = location.pathname;
    try { route = decodeURIComponent(route); } catch { /* keep it as written */ }
    if (/(?:^|\/)(?:gradebook|rosters?|submissions|attendance|students|learners)(?:\/|$)/i.test(route)) return 'address';
    if ([...document.querySelectorAll('[data-student-id],[data-learner-id]')].some(shown)) return 'records';
    for (const table of document.querySelectorAll('table,[role=table],[role=grid],[role=treegrid]')) {
      if (!shown(table)) continue;
      const heads = [...table.querySelectorAll('th,[role=columnheader]')].slice(0, 40).map((cell) => clean(cell.innerText).toLowerCase());
      const rows = table.querySelectorAll('tbody tr,[role=rowgroup] [role=row]').length;
      const people = heads.some((head) => /^(?:students?|learners?|pupils?|student names?|first name|last name|full name|e-?mail(?: address)?|user ?name|parents?|guardians?)\b/.test(head));
      const named = heads.some((head) => /^names?$/.test(head)) &&
        heads.some((head) => /\b(?:scores?|grades?|points|progress|mastery|last active|time spent|attempts|percent)\b|%/.test(head));
      if (rows >= 2 && (people || named)) return 'table';
    }
    return '';
  }

  function nameOf(el) {
    const labelled = clean(el.getAttribute('aria-labelledby')).split(' ').filter(Boolean)
      .map((id) => clean(document.getElementById(id)?.innerText)).join(' ');
    let name = clean(el.getAttribute('aria-label')) || clean(labelled);
    if (!name && el.labels?.length) {
      name = clean([...el.labels].map((label) => {
        const copy = label.cloneNode(true);
        copy.querySelectorAll('input,select,button,textarea').forEach((child) => child.remove());
        return copy.textContent;
      }).join(' '));
    }
    if (!name && !['SELECT', 'INPUT', 'TEXTAREA'].includes(el.tagName)) name = clean(el.innerText);
    if (!name) {
      name = clean(el.getAttribute('title') || el.getAttribute('alt') || el.querySelector('img[alt]')?.getAttribute('alt') ||
        el.querySelector('svg title')?.textContent || el.getAttribute('placeholder') ||
        (el.tagName === 'INPUT' && ['submit', 'button'].includes(el.type) ? el.value : ''));
    }
    return name.slice(0, 120);
  }
  // An icon with no name still says what it is in its markup, often enough.
  function hint(el) {
    const bits = [el.id, el.getAttribute('class'), el.getAttribute('data-testid'), el.getAttribute('data-test'), el.getAttribute('name'),
      el.querySelector('svg use')?.getAttribute('href'), el.querySelector('svg')?.getAttribute('class'),
      el.querySelector('i')?.getAttribute('class')].map((value) => String(value ?? '')).join(' ').toLowerCase();
    const words = ['search', 'menu', 'hamburger', 'close', 'dismiss', 'next', 'previous', 'prev', 'back', 'forward', 'filter',
      'expand', 'collapse', 'more', 'toggle', 'sort'];
    const found = words.find((word) => new RegExp('(?:^|[^a-z])' + word + '(?:[^a-z]|$)').test(bits));
    return found ? ({prev: 'previous', hamburger: 'menu', dismiss: 'close'}[found] || found) + ' (icon)' : '';
  }
  function zoneOf(el) {
    if (el.closest('dialog,[role=dialog],[role=alertdialog],[aria-modal=true]')) return 'dialog';
    if (el.closest('nav,[role=navigation]')) return 'nav';
    if (el.closest('main,[role=main],article')) return 'main';
    if (el.closest('header,[role=banner]')) return 'header';
    if (el.closest('footer,[role=contentinfo]')) return 'footer';
    if (el.closest('aside,[role=complementary]')) return 'aside';
    return 'page';
  }

  // Looking around is free. A change is not: these names mark a control Lulia
  // leaves for the teacher. A lesson may be called "Order of Operations", so the
  // verb has to open the name, except for the few that mean it anywhere.
  const WRITE_FIRST = /^(?:please )?(?:submit|save|update|assign|unassign|post|publish|send|share|invite|enrol+|join|leave|order|upgrade|register|create|upload|import|export|download|print|install|accept|agree|allow|approve|confirm|verify|archive|duplicate|rename|edit|add|favou?rite|bookmark|like|upvote|vote|follow|report|flag|rate|comment|reply|message|e-?mail|contact|chat|start|begin|take|mark|complete|finish|turn in|hand in|redeem|claim|enable|disable|connect|sync|get the app|try (?:it )?free)\b/i;
  const WRITE_ANYWHERE = /\b(?:delete|remove|trash|erase|discard|purchase|buy now|pay|checkout|check out|add to (?:cart|basket|bag|class|library|favou?rites)|subscribe|unsubscribe|unenrol+|donate|sign ?up|sign ?in|sign ?out|log ?in|log ?out|create (?:an )?account)\b/i;
  const VIEW_ONLY = /^(?:apply(?: filters?)?|update results|show (?:results|more|all|less|filters?)|see (?:results|more|all)|view (?:more|all)|load more|search|go|find|filters?|done|clear(?: all| filters?| search)?|reset(?: filters?)?|start (?:a new |new )?search|start over|more|next|previous|back|close|dismiss|skip|not now|no,? thanks|maybe later|reject(?: all)?|decline(?: all)?|(?:only )?necessary(?: only| cookies)?|expand(?: all)?|collapse(?: all)?|menu|open menu|show menu)$/i;
  const LEAVES = /\b(?:log ?out|sign ?out|delete|remove|unsubscribe|unenrol+|checkout|cart)\b/i;
  const PERSONAL = /\b(?:e-?mail|user ?name|password|pass ?code|phone|address|first name|last name|full name|your name|zip|postal|card|cvv|ssn|birth|message|comment|coupon|promo|invite|class code|join code)\b/i;
  const changes = (name) => !VIEW_ONLY.test(name) && (WRITE_FIRST.test(name) || WRITE_ANYWHERE.test(name));

  function searchField(el) {
    const about = [el.getAttribute('name'), el.id, el.getAttribute('placeholder'), el.getAttribute('aria-label'), el.getAttribute('title'),
      el.getAttribute('data-testid')].map((value) => String(value ?? '')).join(' ').replace(/[_-]+/g, ' ');
    if (PERSONAL.test(about)) return false;
    return el.type === 'search' || el.getAttribute('role') === 'searchbox' || !!el.closest('[role=search]') ||
      /search|find|look ?up|keyword|query|filter|(?:^|[^a-z])q(?:[^a-z]|$)|what (?:do|are|would) you/i.test(about);
  }
  // 'search': finding things, which Lulia may submit. 'write': everything else in a form.
  function formKind(form) {
    if (!form) return '';
    // A search that is sent to another site (a search engine, say) would leave the tab Lulia was given.
    let target = null;
    try { target = new URL(form.getAttribute('action') || location.href, location.href); } catch { /* not a form Lulia can send */ }
    if (!target || target.origin !== location.origin) return 'write';
    const fields = [...form.elements].filter((field) => !field.disabled && field.type !== 'hidden' && shown(field));
    if (fields.some((field) => ['password', 'email', 'file', 'tel'].includes(field.type) || field.tagName === 'TEXTAREA')) return 'write';
    const texts = fields.filter((field) => field.tagName === 'INPUT' && ['text', 'search'].includes(field.type));
    if (texts.length > 1 || texts.some((field) => !searchField(field))) return 'write';
    const get = (form.getAttribute('method') || 'get').toLowerCase() === 'get';
    const searching = form.getAttribute('role') === 'search' || !!form.closest('[role=search]') || texts.length === 1;
    return get || searching ? 'search' : 'write';
  }

  const prior = globalThis.__luliaOpenPage;
  const state = prior?.sessionId === data.sessionId ? prior : {sessionId: data.sessionId, ids: new WeakMap(), entries: new Map()};
  function ref(el, variant = 'p') {
    let variants = state.ids.get(el);
    if (!variants) { variants = new Map(); state.ids.set(el, variants); }
    if (!variants.has(variant)) variants.set(variant, (variant === 'o' ? 'o' : 'p') + crypto.randomUUID().replace(/-/g, '').slice(-16));
    return variants.get(variant);
  }

  function describe(el) {
    if (!shown(el) || el.closest(PRIVATE) || el.closest(OURS)) return null;
    const tag = el.tagName;
    const role = (el.getAttribute('role') || '').toLowerCase();
    const form = el.form || el.closest('form');
    const within = formKind(form);
    if (within === 'write') return null;
    const enabled = !el.matches(':disabled,[aria-disabled=true]') && !el.closest('[aria-disabled=true],fieldset:disabled');
    let label = nameOf(el);
    let kind, part, href = '', to, options, value, status = '';

    if (tag === 'A' && el.hasAttribute('href') && ['', 'link', 'menuitem', 'listitem'].includes(role)) {
      const raw = el.getAttribute('href').trim();
      let url = null;
      try { url = new URL(raw, location.href); } catch { /* not a link Lulia can follow */ }
      const script = /^javascript:/i.test(raw) || raw === '' || raw === '#';
      const sameSpot = url && url.origin === location.origin && url.pathname === location.pathname && url.search === location.search;
      if (script || (sameSpot && url.hash !== location.hash)) {
        if (!label || changes(label)) return null;
        kind = 'button'; part = 'link';
      } else {
        if (!url || !/^https?:$/.test(url.protocol) || url.origin !== origin || sameSpot || url.username || url.password ||
            el.hasAttribute('download') || /\.(?:zip|pdf|docx?|xlsx?|pptx?|exe|dmg|mp[34]|mov|csv)$/i.test(url.pathname)) return null;
        to = (url.pathname + (url.search.length <= 80 && !/[A-Za-z0-9_-]{24,}/.test(url.search) ? url.search : '')).slice(0, 110);
        if (!label) label = clean(decodeURI(url.pathname).split('/').filter(Boolean).pop()?.replace(/[-_+]+/g, ' ')).slice(0, 80);
        if (!label || LEAVES.test(label) || LEAVES.test(url.pathname.replace(/[-_/]+/g, ' '))) return null;
        kind = 'link'; part = 'link'; href = url.href;
        if (el.getAttribute('aria-current') && el.getAttribute('aria-current') !== 'false') status = 'current';
      }
    } else if (tag === 'SELECT') {
      if (el.multiple || PERSONAL.test(label)) return null;
      options = [];
      for (const option of el.options) {
        const text = clean(option.label || option.text).slice(0, 80);
        if (option.disabled || !text) continue;
        options.push({el: option, ref: ref(option, 'o'), label: text});
        if (options.length >= 30) break;
      }
      if (!options.length) return null;
      kind = 'select'; part = 'combobox';
      value = clean(el.selectedOptions?.[0]?.label || el.selectedOptions?.[0]?.text).slice(0, 80);
      if (!label) label = 'Choose from the list';
    } else if (tag === 'INPUT' || tag === 'TEXTAREA') {
      const type = tag === 'INPUT' ? el.type : 'textarea';
      if (['text', 'search'].includes(type)) {
        if (el.readOnly || !searchField(el)) return null;
        kind = 'search'; part = 'searchbox';
        value = clean(el.value).slice(0, 80);
        if (!label) label = 'Search';
      } else if (['checkbox', 'radio'].includes(type)) {
        if (!label || changes(label)) return null;
        kind = 'button'; part = type; status = el.checked ? 'checked' : 'unchecked';
      } else if (['submit', 'button', 'image'].includes(type)) {
        if (!label) label = within === 'search' ? 'Search' : '';
        if (!label || changes(label)) return null;
        kind = 'button'; part = 'button';
      } else return null;
    } else {
      const generic = !['BUTTON', 'SUMMARY'].includes(tag) && !role;
      // A plain container that wraps a real link or button is not a control of its own.
      if (generic && (el.querySelector('a[href],button,input,select') || el.parentElement?.closest('a[href],button'))) return null;
      if (tag === 'SUMMARY' && el.parentElement?.tagName !== 'DETAILS') return null;
      if (!label) label = within === 'search' && tag === 'BUTTON' && el.type === 'submit' ? 'Search' : hint(el);
      if (!label || changes(label)) return null;
      kind = 'button';
      part = tag === 'SUMMARY' ? 'disclosure' : ['tab', 'menuitem', 'option', 'checkbox', 'radio', 'switch', 'link'].includes(role) ? role :
        role.startsWith('menuitem') ? 'menuitem' : el.hasAttribute('aria-expanded') || el.hasAttribute('aria-haspopup') ? 'disclosure' : 'button';
      const expanded = tag === 'SUMMARY' ? String(el.parentElement.open) : el.getAttribute('aria-expanded');
      const checked = el.getAttribute('aria-checked');
      if (expanded === 'true' || expanded === 'false') status = expanded === 'true' ? 'expanded' : 'collapsed';
      else if (checked === 'true' || checked === 'false') status = checked === 'true' ? 'checked' : 'unchecked';
      else if (el.getAttribute('aria-selected') === 'true' || el.getAttribute('aria-current') === 'page') status = 'selected';
    }
    const control = {ref: ref(el), kind, role: part, label, enabled, zone: zoneOf(el), onscreen: onScreen(el),
      ...(status && {state: status}), ...(to && {to}), ...(value && {value}),
      ...(options && {options: options.map((option) => ({ref: option.ref, label: option.label}))})};
    const signature = JSON.stringify([kind, part, label, href, options?.map((option) => [option.ref, option.el.value])]);
    return {el, control, signature, href, options};
  }

  function settle(before) {
    // Wait for the page to finish reacting: quiet for a moment, or 2.5 seconds at most.
    return new Promise((resolve) => {
      let last = Date.now(), seen = 0;
      const watch = new MutationObserver((list) => { seen += list.length; last = Date.now(); });
      watch.observe(document.documentElement, {childList: true, subtree: true, attributes: true, characterData: true});
      const started = Date.now();
      const timer = setInterval(() => {
        const now = Date.now();
        if (fingerprint && !safe?.isCurrent(fingerprint)) { clearInterval(timer); watch.disconnect(); resolve({safetyChanged: true}); return; }
        if (now - started >= 250 && (now - last >= 350 || now - started >= 2500)) {
          clearInterval(timer); watch.disconnect();
          const moved = location.href !== before;
          resolve({changed: seen > 0 || moved, ...(moved && {url: location.href})});
        }
      }, 60);
    });
  }

  if (mode === 'observe') {
    const records = recordsPage();
    if (records) return declined(records);
    const terms = [...new Set(clean(data.command).toLowerCase().replace(/[^a-z0-9]+/g, ' ').split(' ').filter((word) => word.length > 3))].slice(0, 14);
    const match = (text) => { const words = new Set(text.toLowerCase().replace(/[^a-z0-9]+/g, ' ').split(' ')); return terms.some((term) => words.has(term)); };
    const selector = 'a[href],button,summary,select,input,[role=button],[role=link],[role=tab],[role=menuitem],[role=menuitemradio],' +
      '[role=menuitemcheckbox],[role=option],[role=checkbox],[role=radio],[role=switch],[role=searchbox],[aria-expanded],[aria-haspopup],[onclick],[tabindex="0"]';
    const found = [], seen = new Set(), outside = new Map();
    const modal = [...document.querySelectorAll('dialog[open],[aria-modal=true]')].find(shown);
    const chatter = /(?:^|\.)(?:facebook|twitter|x|instagram|linkedin|pinterest|tiktok|threads|youtube|youtu|whatsapp|reddit|apple|play\.google)\.[a-z.]+$/;
    for (const el of (modal || document).querySelectorAll(selector)) {
      // A link to another site is named for the teacher, never followed: Lulia was given this tab's site only.
      if (el.tagName === 'A' && el.hasAttribute('href') && outside.size < 60 && shown(el) && !el.closest(PRIVATE) && !el.closest('footer,[role=contentinfo]')) {
        let url = null;
        try { url = new URL(el.getAttribute('href'), location.href); } catch { /* not a link */ }
        if (url && /^https?:$/.test(url.protocol) && url.origin !== origin && !chatter.test(url.hostname)) {
          const name = nameOf(el).slice(0, 100);
          if (name && !LEAVES.test(name) && !WRITE_ANYWHERE.test(name)) outside.set(name + '|' + url.hostname, {label: name, host: url.hostname.toLowerCase().slice(0, 120)});
          continue;
        }
      }
      const item = describe(el);
      if (!item) continue;
      const twin = item.control.kind + '|' + item.control.label + '|' + (item.href || item.control.role);
      if (item.control.kind === 'link' && seen.has(twin)) continue;
      seen.add(twin);
      const c = item.control;
      item.rank = c.zone === 'dialog' ? 0 : match(c.label) ? 1 : c.onscreen ? (c.zone === 'main' ? 2 : 3) : c.zone === 'main' ? 4 : 5;
      found.push(item);
    }
    const caps = {footer: 8, nav: 45, header: 20, aside: 30};
    const used = {};
    const chosen = found.map((item, index) => ({item, index})).sort((a, b) => a.item.rank - b.item.rank || a.index - b.index)
      .filter(({item}) => { const zone = item.control.zone; used[zone] = (used[zone] || 0) + 1; return !caps[zone] || used[zone] <= caps[zone]; })
      .slice(0, MAX_CONTROLS).sort((a, b) => a.index - b.index).map(({item}) => item);
    const scroller = document.scrollingElement || document.documentElement;
    const extras = [];
    if (scroller.scrollHeight - scroller.clientHeight - scroller.scrollTop > 4) extras.push({scroll: 1, label: 'Scroll down'});
    if (scroller.scrollTop > 4) extras.push({scroll: -1, label: 'Scroll up'});
    for (const extra of extras) {
      extra.control = {ref: ref(scroller, 'scroll' + extra.scroll), kind: 'scroll', role: 'scroll', label: extra.label, enabled: true, zone: 'page', onscreen: true};
      extra.signature = extra.label;
    }
    if (data.canGoBack && history.length > 1) {
      extras.push({back: true, signature: 'back', control: {ref: ref(document.documentElement, 'back'), kind: 'link', role: 'back',
        label: 'Back to the previous page', enabled: true, zone: 'page', onscreen: true}});
    }

    // The text a reader would see, without menus, forms' contents or anything marked private.
    const root = modal || [...document.querySelectorAll('main,[role=main]')].find(shown) || document.body;
    const skip = 'script,style,noscript,template,svg,select,textarea,nav,[role=navigation],footer,[role=contentinfo],' + HIDDEN + ',' + PRIVATE + ',' + OURS;
    const blocks = 'p,div,li,h1,h2,h3,h4,h5,h6,tr,section,article,td,th,dt,dd,figcaption,blockquote,summary,label,button,a';
    const visible = new Map();
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let text = '', lastBlock = null, visited = 0;
    while (text.length < MAX_TEXT && visited < 8000 && walker.nextNode()) {
      visited += 1;
      const node = walker.currentNode, parent = node.parentElement;
      const bit = clean(node.nodeValue);
      if (!bit || !parent) continue;
      if (!visible.has(parent)) visible.set(parent, !parent.closest(skip) && (!parent.checkVisibility || parent.checkVisibility({visibilityProperty: true})));
      if (!visible.get(parent)) continue;
      const block = parent.closest(blocks) || root;
      text += (text ? (block === lastBlock ? ' ' : '\n') : '') + bit;
      lastBlock = block;
    }
    const headings = [];
    for (const el of root.querySelectorAll('h1,h2,h3,[role=heading]')) {
      const name = shown(el) && !el.closest(skip) ? clean(el.innerText).slice(0, 120) : '';
      if (name && !headings.includes(name)) headings.push(name);
      if (headings.length >= 10) break;
    }
    const search = location.search.length <= 80 && !/[A-Za-z0-9_-]{24,}/.test(location.search) ? location.search : '';
    const all = [...chosen, ...extras];
    state.entries = new Map(all.map((item) => [item.control.ref, item]));
    state.revision = data.revision; state.href = location.href;
    globalThis.__luliaOpenPage = state;
    let stamp = 2166136261;
    for (const ch of location.href + '|' + all.map((item) => item.control.label + (item.control.state || '') + (item.control.value || '')).join('|') + '|' + text.length) {
      stamp = Math.imul(stamp ^ ch.codePointAt(0), 16777619);
    }
    return {open: true, stamp: (stamp >>> 0).toString(16),
      page: {title: clean(document.title).slice(0, 160), path: (location.pathname + search).slice(0, 200), headings, text: text.slice(0, MAX_TEXT)},
      controls: all.map((item) => item.control),
      elsewhere: [...outside.values()].sort((a, b) => Number(match(b.label)) - Number(match(a.label))).slice(0, 30)};
  }

  if (prior !== state || state.revision !== data.revision || state.href !== location.href) return {stale: true};
  const action = data.action || {}, entry = state.entries.get(action.ref);
  if (!entry) return {stale: true};
  const before = location.href;
  if (entry.back) return action.kind === 'open' ? {back: true} : {stale: true};
  if (entry.scroll) {
    if (action.kind !== 'scroll') return {stale: true};
    const scroller = document.scrollingElement || document.documentElement, from = scroller.scrollTop;
    scroller.scrollBy({top: entry.scroll * Math.max(120, Math.floor(view.h * 0.85)), behavior: 'instant'});
    await new Promise((resolve) => setTimeout(resolve, 450));
    return {changed: Math.abs(scroller.scrollTop - from) > 1};
  }
  const fresh = describe(entry.el);
  if (!fresh || !fresh.control.enabled || fresh.signature !== entry.signature) return {stale: true};
  const {el, control} = fresh;
  if (action.kind === 'open' && control.kind === 'link') return {navigate: fresh.href};
  el.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'});
  if (action.kind === 'click' && control.kind === 'button') {
    const box = el.getBoundingClientRect(), x = box.left + box.width / 2, y = box.top + box.height / 2;
    const send = (type, Kind) => el.dispatchEvent(new Kind(type, {bubbles: true, cancelable: true, composed: true, view: window, button: 0,
      clientX: x, clientY: y, ...(Kind === PointerEvent && {pointerId: 1, pointerType: 'mouse', isPrimary: true})}));
    const done = settle(before);
    send('pointerdown', PointerEvent); send('mousedown', MouseEvent);
    el.focus?.({preventScroll: true});
    send('pointerup', PointerEvent); send('mouseup', MouseEvent);
    el.click();
    return done;
  }
  if (action.kind === 'fill' && control.kind === 'search') {
    const words = clean(action.value).slice(0, 80);
    if (!words) return {stale: true};
    const done = settle(before);
    el.focus({preventScroll: true});
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set;
    if (setter) setter.call(el, words); else el.value = words;
    el.dispatchEvent(new InputEvent('input', {bubbles: true, composed: true, inputType: 'insertText', data: words}));
    el.dispatchEvent(new Event('change', {bubbles: true}));
    await new Promise((resolve) => setTimeout(resolve, 120));
    const key = (type) => el.dispatchEvent(new KeyboardEvent(type, {bubbles: true, cancelable: true, composed: true, key: 'Enter', code: 'Enter', keyCode: 13, which: 13}));
    const untouched = key('keydown');
    key('keypress');
    const form = el.form;
    if (untouched && form && formKind(form) === 'search') { if (form.requestSubmit) form.requestSubmit(); else form.submit(); }
    key('keyup');
    return done;
  }
  if (action.kind === 'select' && control.kind === 'select') {
    const picked = entry.options.find((option) => option.ref === action.option);
    const current = fresh.options.find((option) => option.el === picked?.el && option.ref === action.option);
    if (!current) return {stale: true};
    el.value = current.el.value;
    el.dispatchEvent(new Event('input', {bubbles: true}));
    el.dispatchEvent(new Event('change', {bubbles: true}));
    const result = await settle(before);
    const form = el.form;
    // A plain filter form does nothing until it is sent.
    if (!result.changed && !result.safetyChanged && form && formKind(form) === 'search') {
      const done = settle(before);
      if (form.requestSubmit) form.requestSubmit(); else form.submit();
      return done;
    }
    return result;
  }
  return {stale: true};
}
