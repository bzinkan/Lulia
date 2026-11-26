// A small, strict HTML reader for the test fixtures, so the page reader can be
// tested in plain Node. It gives elements the few things readReportPage uses:
// tagName, children, getAttribute, checkVisibility, innerText, textContent,
// and a select's selectedOptions. It handles well-formed pages only and throws
// on anything else; a real browser check covers the rest.

const VOID = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr']);
const RAW = new Set(['script', 'style']);
const BLOCKS = new Set(['HTML', 'BODY', 'DIV', 'P', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'UL', 'OL', 'LI', 'TABLE', 'THEAD',
  'TBODY', 'TFOOT', 'TR', 'HEADER', 'NAV', 'MAIN', 'ASIDE', 'SECTION', 'FORM', 'FOOTER', 'DL', 'DT', 'DD', 'ARTICLE']);
const NEVER_SHOWN = new Set(['HEAD', 'SCRIPT', 'STYLE', 'TEMPLATE', 'TITLE', 'META', 'LINK']);
const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', ndash: '–', mdash: '—', middot: '·' };

function decode(text) {
  return text.replace(/&(#\d+|#x[\da-f]+|[a-z]+);/gi, (whole, name) => {
    if (name[0] === '#') return String.fromCodePoint(name[1].toLowerCase() === 'x' ? parseInt(name.slice(2), 16) : Number(name.slice(1)));
    if (!Object.hasOwn(ENTITIES, name)) throw new Error('Unknown entity ' + whole);
    return ENTITIES[name];
  });
}

class Text {
  constructor(text) {
    this.text = text;
  }
}

class Element {
  constructor(tag, attributes, parent) {
    this.tagName = tag.toUpperCase();
    this.attributes = attributes;
    this.parentElement = parent;
    this.childNodes = [];
  }

  get children() {
    return this.childNodes.filter((node) => node instanceof Element);
  }

  getAttribute(name) {
    return Object.hasOwn(this.attributes, name) ? this.attributes[name] : null;
  }

  hiddenSelf() {
    const style = this.getAttribute('style') ?? '';
    return NEVER_SHOWN.has(this.tagName) || this.getAttribute('hidden') !== null
      || /display\s*:\s*none/i.test(style) || /visibility\s*:\s*hidden/i.test(style);
  }

  checkVisibility() {
    for (let el = this; el; el = el.parentElement) if (el.hiddenSelf()) return false;
    return true;
  }

  get textContent() {
    return this.childNodes.map((node) => (node instanceof Text ? node.text : node.textContent)).join('');
  }

  get text() {
    return this.textContent.replace(/\s+/g, ' ').trim();
  }

  get selectedOptions() {
    if (this.tagName !== 'SELECT') return undefined;
    const options = this.children.filter((child) => child.tagName === 'OPTION');
    const chosen = options.filter((option) => option.getAttribute('selected') !== null);
    return chosen.length ? chosen.slice(0, 1) : options.slice(0, 1);
  }

  get innerText() {
    const out = [];
    render(this, out, true);
    return out.join('').replace(/[ \t]*\n[ \t]*/g, '\n').replace(/\n+/g, '\n').trim();
  }
}

function render(node, out, top = false) {
  if (node instanceof Text) {
    out.push(node.text.replace(/\s+/g, ' '));
    return;
  }
  if (!top && node.hiddenSelf()) return;
  if (node.tagName === 'BR') {
    out.push('\n');
    return;
  }
  if (node.tagName === 'SELECT') {
    out.push(node.selectedOptions[0]?.text ?? '');
    return;
  }
  const block = BLOCKS.has(node.tagName);
  if (block) out.push('\n');
  for (const child of node.childNodes) render(child, out);
  if (node.tagName === 'TD' || node.tagName === 'TH') out.push('\t');
  if (block) out.push('\n');
}

function attributesOf(source) {
  const attributes = {};
  const pattern = /([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g;
  let match;
  while ((match = pattern.exec(source))) {
    attributes[match[1].toLowerCase()] = decode(match[2] ?? match[3] ?? match[4] ?? '');
  }
  return attributes;
}

export function parseHtml(html) {
  const root = new Element('#document', {}, null);
  let current = root;
  let index = 0;
  while (index < html.length) {
    if (html.startsWith('<!--', index)) {
      const end = html.indexOf('-->', index);
      if (end < 0) throw new Error('Unclosed comment');
      index = end + 3;
    } else if (html.startsWith('<!', index)) {
      index = html.indexOf('>', index) + 1;
    } else if (html.startsWith('</', index)) {
      const end = html.indexOf('>', index);
      const tag = html.slice(index + 2, end).trim().toLowerCase();
      if (current.tagName !== tag.toUpperCase()) throw new Error(`Expected </${current.tagName.toLowerCase()}>, found </${tag}>`);
      current = current.parentElement;
      index = end + 1;
    } else if (html[index] === '<') {
      const end = html.indexOf('>', index);
      const body = html.slice(index + 1, end);
      const tag = body.match(/^[a-zA-Z][\w-]*/)[0].toLowerCase();
      const element = new Element(tag, attributesOf(body.slice(tag.length).replace(/\/$/, '')), current);
      current.childNodes.push(element);
      index = end + 1;
      if (RAW.has(tag)) {
        const close = html.toLowerCase().indexOf(`</${tag}>`, index);
        element.childNodes.push(new Text(html.slice(index, close)));
        index = close + tag.length + 3;
      } else if (!VOID.has(tag) && !body.endsWith('/')) {
        current = element;
      }
    } else {
      const end = html.indexOf('<', index);
      const stop = end < 0 ? html.length : end;
      current.childNodes.push(new Text(decode(html.slice(index, stop))));
      index = stop;
    }
  }
  if (current !== root) throw new Error(`Unclosed <${current.tagName.toLowerCase()}>`);
  const htmlElement = root.children.find((child) => child.tagName === 'HTML');
  const find = (el, tag) => el.children.find((child) => child.tagName === tag);
  return {
    documentElement: htmlElement,
    body: find(htmlElement, 'BODY'),
    title: find(find(htmlElement, 'HEAD') ?? htmlElement, 'TITLE')?.text ?? '',
  };
}
