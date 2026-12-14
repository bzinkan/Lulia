import assert from 'node:assert/strict';
import test from 'node:test';
import vm from 'node:vm';
import { readingSource } from '../reader/reading-source.js';
import { parseHtml } from './miniDom.mjs';

// Minimal walker and range for the bundled browser code. First and last visible
// characters are intentionally outside the selection.
function snapshot(markup) {
  const document = parseHtml('<html><body>' + markup + '</body></html>');
  const root = document.documentElement.children[0];
  const nodes = [];
  function walk(el) {
    el.nodeType = 1;
    el.isConnected = true;
    el.closest = selector => {
      for (let p = el; p; p = p.parentElement) {
        if (selector.split(',').includes(p.tagName.toLowerCase())) return p;
      }
      return null;
    };
    for (const child of el.childNodes) {
      nodes.push(child);
      if (child.tagName) walk(child);
      else Object.assign(child, {nodeType:3, parentElement:el, data:child.text, length:child.text.length});
    }
  }
  walk(root);
  document.querySelectorAll = () => [];
  document.createTreeWalker = (_, mask) => {
    const chosen = nodes.filter(node => node.tagName ? mask & 1 : mask & 4);
    return { nextNode: () => chosen.shift() };
  };
  const start = nodes.find(n => n.nodeType === 3);
  const end = nodes.at(-1);
  const range = { commonAncestorContainer:root, startContainer:start, startOffset:1, endContainer:end, endOffset:end.length-1,
    intersectsNode:()=>true, cloneRange() { return { ...this }; } };
  document.getSelection = () => ({rangeCount:1,isCollapsed:false,getRangeAt:()=>range});
  const data = vm.runInNewContext('(' + readingSource + ')()', {
    document, location:new URL('https://earth.example/read'), URL, Node:{TEXT_NODE:3,ELEMENT_NODE:1},
    NodeFilter:{SHOW_TEXT:4,SHOW_ELEMENT:1},
    getComputedStyle: el => ({display: ['P','DIV','BODY'].includes(el.tagName) ? 'block':'inline'}),
  });
  return { data, start, range };
}

test('paragraph and line boundaries separate words while inline emphasis preserves spelling', () => {
  const {data} = snapshot('<p>#Wet<b>land</b>s</p><p>store<br>water#</p>');
  assert.equal(data.selection.blocks[0].text, 'Wetlands store water');
});

test('an original range survives focus changes while hidden text, forms and stale edits stay out', () => {
  const {data, start, range} = snapshot('<p>#One <span hidden>private</span><button>secret</button>two#</p>');
  assert.equal(data.selection.blocks[0].text, 'One two');
  range.startOffset = 2;
  assert.equal(data.selection.unchanged(), true);
  start.data = '#New ';
  assert.equal(data.selection.unchanged(), false);
});
