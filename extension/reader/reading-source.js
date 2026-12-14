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
  const attribution = new URL(location.href).hostname.slice(0, 200);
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
  const roots = Array.from(document.querySelectorAll('article,main,[role="main"]')).filter(visible);
  const articles = roots.filter(el => el.tagName === 'ARTICLE');
  const root = articles.length === 1 ? articles[0] : !articles.length && roots.length === 1 ? roots[0] : null;
  if (!root) return result;
  const paragraphs = root.querySelectorAll('p');
  const blocks = [];
  let total = 0;
  for (let i = 0; i < paragraphs.length && i < 500; i++) {
    if (!visible(paragraphs[i])) continue;
    const text = collect(paragraphs[i]);
    if (text === '') continue;
    if (text === null || privateText(text) || (total += text.length) > 20000 || blocks.length >= 200 || paragraphs.length > 500) {
      result.article = { kind: 'article', title: 'Choose an excerpt', attribution: '', blocks: [],
        hint: 'Highlight a shorter reading or paste it in Lulia' };
      return result;
    }
    blocks.push({ id: i + 1, text });
  }
  if (total >= 80) {
    const heading = Array.from(root.querySelectorAll('h1')).find(visible);
    const title = clean(heading ? collect(heading) || '' : document.title || '').slice(0, 180);
    result.article = { kind: 'article', title: title && !privateText(title) && !/[<>@]/.test(title) ? title : 'Article', attribution, blocks };
  }
  return result;
}
