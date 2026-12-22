// The extra DOM the article reader uses, on top of miniDom: simple selector
// lists, closest, contains and a tree walker. Nothing here renders a page; the
// browser check covers layout.
import { parseHtml } from './miniDom.mjs';

const simple = /^([\w-]+)?((?:\.[\w-]+|\[[^\]]+\])*)(?::not\((.+)\))?$/;

function matches(el, selector) {
  return selector.split(',').some(part => {
    const [, tag, rest, not] = part.trim().match(simple) ?? [];
    if (rest === undefined) throw new Error('Unsupported selector ' + part);
    if (tag && el.tagName !== tag.toUpperCase()) return false;
    for (const piece of rest.match(/\.[\w-]+|\[[^\]]+\]/g) ?? []) {
      if (piece[0] === '.') {
        if (!(el.getAttribute('class') ?? '').split(/\s+/).includes(piece.slice(1))) return false;
        continue;
      }
      const [, name, how = '', value, loose] = piece.match(/^\[([\w-]+)(?:([*^])?="([^"]*)"( i)?)?\]$/) ?? [];
      if (!name) throw new Error('Unsupported selector ' + part);
      let found = el.getAttribute(name), wanted = value;
      if (found === null) return false;
      if (loose) [found, wanted] = [found.toLowerCase(), wanted.toLowerCase()];
      if (value !== undefined && !(how === '*' ? found.includes(wanted) : how === '^' ? found.startsWith(wanted) : found === wanted)) return false;
    }
    return !(not && matches(el, not));
  });
}

export function equip(document) {
  const order = [];
  function walk(el) {
    el.nodeType = 1;
    el.isConnected = true;
    order.push(el);
    for (const child of el.childNodes) {
      if (child.tagName) walk(child);
      else {
        Object.assign(child, { nodeType: 3, parentElement: el, data: child.text, length: child.text.length });
        order.push(child);
      }
    }
    el.contains = other => { for (let p = other; p; p = p.parentElement) if (p === el) return true; return false; };
    el.closest = selector => { for (let p = el; p; p = p.parentElement) if (matches(p, selector)) return p; return null; };
    el.querySelectorAll = selector => order.filter(node => node.tagName && node !== el && el.contains(node) && matches(node, selector));
  }
  walk(document.documentElement);
  document.querySelectorAll = document.documentElement.querySelectorAll;
  document.createTreeWalker = (root, mask) => {
    const chosen = order.filter(node => node !== root && root.contains(node.tagName ? node : node.parentElement)
      && (node.tagName ? mask & 1 : mask & 4));
    return { nextNode: () => chosen.shift() ?? null };
  };
  return document;
}

export const readingPage = (body, title = 'Reading') =>
  equip(parseHtml('<html><head><title>' + title + '</title></head><body>' + body + '</body></html>'));
