// Snapshot only rendered instructional text. Exclude student tables and interactive regions,
// even when an intentional drag starts in prose and ends inside a control.
export function readingSource() {
  const excluded = 'script,style,template,form,input,textarea,select,button,[contenteditable]:not([contenteditable="false"]),'
    + '[role="textbox"],aside,nav,footer,header,dialog,[role="navigation"],[role="complementary"],table,[role="grid"],'
    + '[role="table"],[hidden],[inert],[aria-hidden="true"],[data-ad],.comments,.sidebar,.advertisement';
  const visible = el => el && !el.closest(excluded) && el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  const clean = text => text.replace(/\s+/g, ' ').trim();
  const privateText = text => /[\w.+-]+@[\w.-]+\.\w+|https?:\/\/|\b(?:password|token|student[_ -]?id)\s*[:=]/i.test(text);
  const result = {};
  const chosen = document.getSelection?.();
  // Lulia turns down a source name that looks like a web address, so a site is named without its www.
  const attribution = new URL(location.href).hostname.replace(/\bwww\./g, '').slice(0, 200);
  function collect(root, range) {
    let value = '', count = 0;
    let previousBlock;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (++count > 5000) return null;
      if (range && !range.intersectsNode(node)) continue;
      if (node.nodeType === Node.ELEMENT_NODE) {
        if (node.tagName === 'BR' && visible(node)) value += ' ';
        continue;
      }
      if (!visible(node.parentElement)) continue;
      // A markup boundary within a word (e.g. bold) adds no space. A new
      // paragraph, list item, heading or block does.
      const block = node.parentElement.closest('p,li,h1,h2,h3,h4,h5,h6,section,div,blockquote,pre,dt,dd');
      if (value && block !== previousBlock) value += ' ';
      previousBlock = block;
      const start = range?.startContainer === node ? range.startOffset : 0;
      const end = range?.endContainer === node ? range.endOffset : node.length;
      value += node.data.slice(start, end);
      if (value.length > 20000) return null;
    }
    return clean(value);
  }
  if (chosen?.rangeCount === 1 && !chosen.isCollapsed) {
    const range = chosen.getRangeAt(0).cloneRange();
    const parent = n => n.nodeType === Node.TEXT_NODE ? n.parentElement : n;
    const root = parent(range.commonAncestorContainer);
    if (!visible(parent(range.startContainer)) || !visible(parent(range.endContainer))) return {};
    const text = collect(root, range);
    if (text && !privateText(text)) {
      result.selection = { kind: 'selection', title: 'Selected passage', attribution, blocks: [{ id: 1, text }] };
      // Focus changes in the dialog can clear the live selection. Validate the original range instead.
      result.selection.unchanged = () => root.isConnected && collect(root, range) === text;
    } else result.selection = { kind: 'selection', title: 'Choose a shorter passage', attribution: '', blocks: [], hint: 'Paste permitted text in Lulia' };
  }
  // Lulia turns down a whole reading over one of these. Leave out that paragraph and keep the rest.
  const refused = text => privateText(text) || /[\x00-\x1f]|(?:file|blob):\/\/|<(?:script|input|textarea|iframe|form)\b/i.test(text)
    || /\bstudent\s*#|\b(?:student\s*(?:id|number|email)|student\s+name[\s|,:-]+(?:score|grade)|gradebook|access_token|password)\b/i.test(text);

  // A page with no single article or main area. Take the smallest part of the page that holds
  // most of its full sentences. Short teasers and link lists never add up to one.
  function densest() {
    const weights = new Map();
    let all = 0;
    for (const p of Array.from(document.querySelectorAll('p')).slice(0, 1500)) {
      const length = visible(p) ? clean(p.textContent).length : 0;
      if (length < 80) continue;
      all += length;
      for (let el = p.parentElement, up = 0; el && el.tagName !== 'HTML' && up < 4; el = el.parentElement, up++) {
        weights.set(el, (weights.get(el) || 0) + length);
      }
    }
    for (const share of [.85, .6]) {
      let best = null;
      for (const [el, weight] of weights) {
        if (weight >= 1500 && weight >= all * share && (!best || best.contains(el))) best = el;
      }
      if (best) return best;
    }
    return null;
  }

  function read(root) {
    const heads = ['h2', 'h3'].find(tag => Array.from(root.querySelectorAll(tag)).filter(visible).length > 1);
    const blocks = [];
    let section = '', id = 0, total = 0, left = 0, cut = false;
    for (const el of root.querySelectorAll(heads ? heads + ',p' : 'p')) {
      if (el.tagName !== 'P') {
        if (visible(el)) section = (collect(el) || '').slice(0, 120);
        continue;
      }
      // Far more than one handoff carries, and still quick to read on a very long page.
      if (++id > 1000 || total > 150000) { cut = true; break; }
      if (!visible(el)) continue;
      const text = collect(el);
      if (text === '') continue;
      if (text === null || refused(text)) { left++; continue; }
      blocks.push({ id, text, ...(section ? { section } : {}) });
      total += text.length;
    }
    return { root, blocks, total, left, cut };
  }

  // The page's own heading, wherever it sits. A browser title often ends with the site's name.
  function pageTitle(root) {
    const inside = Array.from(root.querySelectorAll('h1')).find(visible);
    const whole = clean((document.title || '').replace(/\p{Cf}/gu, '').replace(/\p{Cc}/gu, ' '));
    if (inside) return clean((collect(inside) || '').replace(/\p{Cf}/gu, '')) || whole;
    const outside = Array.from(document.querySelectorAll('h1'))
      .filter(el => !el.closest('nav,footer,aside,dialog,[hidden],[aria-hidden="true"]') && el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }))
      .map(el => clean(el.textContent)).find(text => text && whole.toLowerCase().includes(text.toLowerCase()));
    if (outside) return outside;
    const [, start, last] = whole.match(/^(.+)\s+[|·–—-]\s+([^|·–—]+)$/) || [];
    const words = last?.toLowerCase().match(/[a-z0-9]+/g);
    return words?.every(word => attribution.includes(word)) ? start : whole;
  }

  const roots = Array.from(document.querySelectorAll('article,main,[role="main"]')).filter(visible);
  const articles = roots.filter(el => el.tagName === 'ARTICLE');
  const root = articles.length === 1 ? articles[0] : !articles.length && roots.length === 1 ? roots[0] : null;
  let found = root && read(root);
  if (!found || found.total < 1500) {
    const other = densest();
    const longer = other && other !== root && read(other);
    if (longer && longer.total >= 1500) found = longer;
  }
  // One short line on a page is a slogan or a notice, not a reading.
  if (!found || found.total < (found.blocks.length > 1 ? 80 : 300)) return result;
  const title = pageTitle(found.root).slice(0, 180);
  result.article = { kind: 'article', title: title && !privateText(title) && !/[<>@]|:\/\/|\bwww\.|\b(?:auth|signature)\s*[:=]/i.test(title) ? title : 'Article',
    attribution, blocks: found.blocks, ...(found.left ? { left: found.left } : {}), ...(found.cut ? { cut: true } : {}) };
  return result;
}
