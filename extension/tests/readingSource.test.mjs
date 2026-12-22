import assert from 'node:assert/strict';
import test from 'node:test';
import vm from 'node:vm';
import { readingSource } from '../reader/reading-source.js';
import { parseHtml } from './miniDom.mjs';
import { readingPage } from './readingDom.mjs';
import { cleanReaderSource } from '../../dashboard/src/lib/readerSourceTransfer.mjs';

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

function article(body, title, href = 'https://en.earth.example/read') {
  const document = readingPage(body, title);
  const result = vm.runInNewContext('(' + readingSource + ')()', {
    document, location: new URL(href), URL, Node: { TEXT_NODE: 3, ELEMENT_NODE: 1 }, NodeFilter: { SHOW_TEXT: 4, SHOW_ELEMENT: 1 },
  });
  return result.article && JSON.parse(JSON.stringify(result.article));
}
const line = 'Rain falls on the hills and runs into the river below them. ';
const p = (count = 2) => '<p>' + line.repeat(count) + '</p>';

test('one private paragraph is left out and counted, and the rest of the article stays', () => {
  const found = article('<main>' + p() + '<p>Write to pat@earth.example for a copy.</p><p>See https://earth.example/more today.</p>'
    + '<p>Open the gradebook to begin.</p>' + p() + '<aside>' + p() + '</aside></main>');
  assert.deepEqual(found.blocks.map(block => block.id), [1, 5]);
  assert.equal(found.left, 3);
  assert.doesNotMatch(JSON.stringify(found), /pat@|https|gradebook/);
});

test('paragraphs keep the heading above them, and a long article is read in full', () => {
  const found = article('<main><h1>Rain</h1>' + p() + '<h2>Clouds</h2>' + p(150) + '<h3>High clouds</h3>' + p(150) + '<h2>Rivers</h2>' + p(150) + '</main>');
  assert.deepEqual(found.blocks.map(block => block.section), [undefined, 'Clouds', 'Clouds', 'Rivers']);
  assert.ok(found.blocks.reduce((total, block) => total + block.text.length, 0) > 20000);
  assert.equal(found.title, 'Rain');
  assert.equal(found.cut, undefined);
  assert.equal(article('<main>' + p().repeat(1005) + '</main>').cut, true);
});

test('a page with no marked article gives its main text, and never teasers, menus or a short page', () => {
  const story = '<div class="page"><div class="story">' + p(6).repeat(5) + '</div><div class="more"><p>Read about the wind next.</p></div></div>';
  assert.equal(article(story).blocks.length, 5);
  assert.equal(article('<div class="story">' + p(6).repeat(3) + '</div>'), undefined);
  assert.equal(article('<div>' + '<p>Learn more about the wind today.</p>'.repeat(90) + '</div>'), undefined);
  assert.equal(article('<main>' + p(4) + '</main>'), undefined);
  assert.equal(article('<main>' + p(6) + '</main>').blocks.length, 1);
  assert.equal(article('<nav>' + p(6).repeat(5) + '</nav>'), undefined);
  assert.equal(article('<div hidden>' + p(6).repeat(5) + '</div>'), undefined);
});

test('a title loses the name of its own site and nothing else', () => {
  const body = '<main>' + p() + p() + '</main>';
  assert.equal(article(body, 'Water cycle - Earth').title, 'Water cycle');
  assert.equal(article(body, 'Water cycle | Rain and snow').title, 'Water cycle | Rain and snow');
  assert.equal(article(body, 'Earth').title, 'Earth');
  assert.equal(article('<header><h1>Site menu</h1></header><h1>Why it rains</h1>' + body, 'Why it rains: facts for class').title, 'Why it rains');
});

test('Lulia accepts what is read from a www. site, whatever is in the page’s title', () => {
  const body = heading => '<main>' + heading + p() + p() + '</main>';
  for (const [heading, title, expected] of [
    ['<h1>Photo\u00adsynthesis</h1>', 'x', 'Photosynthesis'], ['', 'Rain\u200e and snow', 'Rain and snow'], ['', 'Photo\u00adsynthesis', 'Photosynthesis'],
    ['', 'www.earth.example', 'Article'], ['', 'Is 3 &gt; 2?', 'Article'],
  ]) {
    const found = article(body(heading), title, 'https://www.earth.example/read');
    assert.equal(found.attribution, 'earth.example');
    assert.equal(found.title, expected);
    const { kind, attribution, blocks } = found;
    assert.ok(cleanReaderSource({ kind, action: 'worksheet', title: found.title, attribution, blocks }), title);
  }
});
