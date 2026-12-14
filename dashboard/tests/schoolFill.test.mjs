import assert from 'node:assert/strict';
import test from 'node:test';
import { FILL_MARK, FILL_SOURCE, bookmarkHref, fillKey, scoresForBookmark } from '../src/lib/schoolFill.mjs';

// Every name below is made up.
const preview = {
  column: { title: 'Ratios Quiz', possible: 10 },
  rows: [
    { name: 'Flint, Maya', value: '7' },
    { name: 'Morita, Hana', value: '' },
    { name: 'Reed, Jordan', value: '9.5' },
  ],
};

test('Lulia copies a header and one line for each student with a score', () => {
  assert.equal(scoresForBookmark(preview), `${FILL_MARK}\tRatios Quiz\t10\nFlint, Maya\t7\nReed, Jordan\t9.5`);
  assert.equal(scoresForBookmark({ column: { title: 'Lab' }, rows: [] }), `${FILL_MARK}\tLab\t`);
});

test('the copied scores say which class they are from, and the bookmark refuses a page of another subject', () => {
  const copied = scoresForBookmark(preview, { name: '5 Mathematics', subject: 'Mathematics' });
  assert.equal(copied.split('\n')[0], `${FILL_MARK}\tRatios Quiz\t10\t5 Mathematics\tmath`);
  const run = (heading, newest = '') => {
    const boxes = { 'Flint, Maya': { value: '', style: {}, dispatchEvent() {} }, 'Reed, Jordan': { value: '', style: {}, dispatchEvent() {} } };
    let said = '';
    const nodes = { '.lf-close': {}, '.lf-go': {}, '.lf-text': { value: newest ? copied.replace('\tmath', '\tmath\t' + newest) : copied }, '.lf-any': {}, '.lf-body': { set innerHTML(v) { said = v; } } };
    const panel = { style: {}, remove() {}, set innerHTML(v) {}, querySelector: (s) => nodes[s] };
    const table = { contains: (box) => Object.values(boxes).includes(box), querySelectorAll: () => Object.entries(boxes).map(([name, box]) => ({ cells: [{ innerText: name }], querySelector: () => box })) };
    let current = null;
    const doc = { getElementById: () => current, createElement: () => panel, body: { appendChild(el) { current = el; }, innerText: '' },
      querySelector: (s) => (s === '#tblAssignmentGrades' ? table : { textContent: 'Ratios Quiz' }),
      querySelectorAll: () => [{ textContent: 'Ratios Quiz' }, { textContent: heading }] };
    new Function('document', 'navigator', 'Event', `(${FILL_SOURCE})()`)(doc, {}, class {});
    nodes['.lf-go'].onclick();
    return { said, values: Object.values(boxes).map((b) => b.value), anyway: () => nodes['.lf-any'].onclick(), now: () => Object.values(boxes).map((b) => b.value) };
  };
  const science = run('Grade 5 Science');
  assert.match(science.said, /Nothing was filled\.<\/b> These scores are from <b>5 Mathematics<\/b>, and this page looks like <b>science/);
  assert.deepEqual(science.values, ['', '']);
  science.anyway();
  assert.deepEqual(science.now(), ['7', '9.5'], 'the teacher can say it is the right class');
  assert.deepEqual(run('Mathematics 5').values, ['7', '9.5']);
  assert.deepEqual(run('Homeroom').values, ['7', '9.5'], 'a page that names no subject is filled as before');
  assert.doesNotMatch(run('Homeroom').said, /older one/);
  assert.match(run('Homeroom', 99).said, /This Lulia bookmark is an older one\. The newest is in Lulia, under Settings\./);
});

test('the bookmark is one self-contained piece of code that never presses save', () => {
  const href = bookmarkHref();
  assert.ok(href.startsWith('javascript:'));
  const code = decodeURIComponent(href.slice('javascript:'.length));
  assert.doesNotThrow(() => new Function(code));                 // it parses on its own, with nothing imported
  const source = FILL_SOURCE;
  assert.doesNotMatch(source, /\bimport\b|\bfetch\(|XMLHttpRequest|\.submit\(|\.click\(\)/);
  assert.doesNotMatch(source, /Save Grades['"]?\)/);              // it names Save Grades only to tell the teacher to press it
  assert.match(source, /input\.points/);                         // only OptionC's Points boxes are filled
  assert.ok(href.length < 11500, `the bookmark is ${href.length} characters`);
});

// A made-up grades page: each row is a name and a Points box. The bookmark's own code runs against it.
function gradesPage(pageNames, copied, { origin = 'https://lulia.example', popup = true, via = 'bookmark', subject = 'Mathematics', assignment = 'Ratios Quiz' } = {}) {
  const boxes = Object.fromEntries(pageNames.map((name) => [name, { value: '', style: {}, dispatchEvent() {} }]));
  const state = { clipboardReads: 0, said: '', more: { textContent: '' }, opened: [], posted: [], listener: null };
  let assignmentId = '1';
  const ask = { onclick: null };
  const nodes = { '.lf-close': {}, '.lf-go': {}, '.lf-text': { value: copied }, '.lf-any': {},
    '.lf-body': { set innerHTML(v) { state.said = v; } }, '.lf-ask': ask, '.lf-more': state.more };
  const panel = { style: {}, remove() {}, set innerHTML(v) {}, querySelector: (s) => nodes[s] };
  const table = { contains: (box) => Object.values(boxes).includes(box), querySelectorAll: () => Object.entries(boxes).map(([name, box]) => ({ cells: [{ innerText: name }], querySelector: () => box })) };
  let currentPanel = null;
  panel.remove = () => { currentPanel = null; };
  const doc = { getElementById: () => currentPanel, createElement: () => panel,
    body: { appendChild(el) { currentPanel = el; }, innerText: '' },
    querySelector: (s) => (s === '#tblAssignmentGrades' ? table : { textContent: assignment, value: assignmentId }),
    querySelectorAll: () => [{ textContent: assignment, value: assignmentId }, { textContent: subject }] };
  const tab = { postMessage: (message, to) => state.posted.push({ message: JSON.parse(JSON.stringify(message)), to }) };
  const win = { open: (url) => { state.opened.push(url); return popup ? tab : null; }, addEventListener: (_, fn) => { state.listener = fn; }, removeEventListener() { state.listener = null; }, setTimeout: () => 1, clearTimeout() {} };
  const nonce = '6d19d92a-765a-4137-bd41-0295de353802';
  const nav = { clipboard: { readText() { state.clipboardReads++; return Promise.resolve(''); } } };
  const launch = () => new Function('document', 'navigator', 'Event', 'window', 'crypto', 'via',
    '(' + FILL_SOURCE.replace('__LULIA_ORIGIN__', origin) + ')(via)')(doc, nav, class {}, win, { randomUUID: () => nonce }, via);
  launch();
  nodes['.lf-go'].onclick();
  return { state, ask, tab, nonce, origin, launch, review: () => nodes['.lf-any'].onclick(), changeAssignmentId(id) { assignmentId = id; }, close: () => nodes['.lf-close'].onclick(), changeSubject(name) { subject = name; }, values: () => Object.fromEntries(Object.entries(boxes).map(([name, box]) => [name, box.value])),
    shaded: () => Object.entries(boxes).filter(([, box]) => box.style.background).map(([name]) => name), boxes };
}

const head = `${FILL_MARK}\tRatios Quiz\t10\t6 Mathematics\tmath\t8\tclass-1`;

test('the copied scores carry the class id after the version, where an older bookmark does not look', () => {
  const copied = scoresForBookmark(preview, { name: '6 Mathematics', subject: 'Mathematics', class_id: 'class-1' }, 8);
  assert.equal(copied.split('\n')[0], head);
});

test('a name the page spells another way is never filled by guess: the bookmark offers to check it with Lulia', () => {
  const page = gradesPage(["Rivers, Jae'lyn", 'Flint, Maya', 'Winters, Nicole', 'Okafor, Tobi'],
    `${head}\nJay'lyn Rivers\t10\nMaya Flint\t7\nNichole Winters\t9`);
  assert.deepEqual(page.values(), { "Rivers, Jae'lyn": '', 'Flint, Maya': '7', 'Winters, Nicole': '', 'Okafor, Tobi': '' });
  assert.match(page.state.said, /Filled 1 box/);
  assert.match(page.state.said, /Not on this page: Jay'lyn Rivers, Nichole Winters\./);
  assert.match(page.state.said, /This page may spell them another way\. <button type="button" class="lf-ask"/);
  assert.deepEqual(page.state.opened, [], 'nothing opens until the teacher presses it');

  page.ask.onclick();
  assert.deepEqual(page.state.opened, [`${page.origin}/grades/optionc#${page.nonce}`]);
  const ready = { type: 'lulia-optionc-ready', nonce: page.nonce };
  page.state.listener({ source: {}, origin: page.origin, data: ready });                       // another window
  page.state.listener({ source: page.tab, origin: 'https://elsewhere.example', data: ready }); // another site
  page.state.listener({ source: page.tab, origin: page.origin, data: { ...ready, nonce: 'other' } });
  assert.equal(page.state.posted.length, 0, 'only the Lulia window it opened is answered');
  page.state.listener({ source: page.tab, origin: page.origin, data: ready });
  assert.deepEqual(page.state.posted, [{ to: page.origin, message: { type: 'lulia-optionc-names', nonce: page.nonce, bookmark: 0, via: 'bookmark',
    classId: 'class-1', className: '6 Mathematics', missing: ["Jay'lyn Rivers", 'Nichole Winters'],
    page: ["Rivers, Jae'lyn", 'Flint, Maya', 'Winters, Nicole', 'Okafor, Tobi'] } }], 'names only: no score leaves the page');

  // Lulia answers with the pairs the teacher agreed to. A pair can only fill a score that was copied and not placed.
  const fill = { type: 'lulia-optionc-fill', nonce: page.nonce, pairs: [["Jay'lyn Rivers", "Rivers, Jae'lyn"], ['Maya Flint', 'Okafor, Tobi'], null] };
  page.state.listener({ source: page.tab, origin: 'https://elsewhere.example', data: fill });
  assert.equal(page.values()["Rivers, Jae'lyn"], '', 'a fill from anywhere but Lulia does nothing');
  page.state.listener({ source: page.tab, origin: page.origin, data: fill });
  assert.deepEqual(page.values(), { "Rivers, Jae'lyn": '10', 'Flint, Maya': '7', 'Winters, Nicole': '', 'Okafor, Tobi': '' });
  assert.deepEqual(page.shaded(), ["Rivers, Jae'lyn", 'Flint, Maya']);
  assert.match(page.state.more.textContent, /^Filled 1 more box, shaded yellow/);
});

test('a box that already holds another score is left alone when Lulia answers, and a blocked pop-up says so', () => {
  const page = gradesPage(["Rivers, Jae'lyn"], `${head}\nJay'lyn Rivers\t10`);
  page.boxes["Rivers, Jae'lyn"].value = '10';
  page.boxes["Rivers, Jae'lyn"].dispatchEvent = () => assert.fail('An occupied Points box must emit no events');
  page.ask.onclick();
  page.state.listener({ source: page.tab, origin: page.origin, data: { type: 'lulia-optionc-fill', nonce: page.nonce, pairs: [["Jay'lyn Rivers", "Rivers, Jae'lyn"]] } });
  assert.equal(page.values()["Rivers, Jae'lyn"], '10');
  assert.match(page.state.more.textContent, /^Filled 0 more boxes/);

  const blocked = gradesPage(["Rivers, Jae'lyn"], `${head}\nJay'lyn Rivers\t10`, { popup: false });
  blocked.ask.onclick();
  assert.match(blocked.ask.textContent, /Allow pop-ups.*retry/);
  assert.equal(typeof blocked.ask.onclick, 'function');
  assert.equal(blocked.state.listener, null);
});

test('no check is offered when no name on the page shares a word with the missing one, or outside the Lulia bookmark', () => {
  const none = gradesPage(['Flint, Maya', 'Okafor, Tobi'], `${head}\nZed Nobody\t5\nMaya Flint\t7`);
  assert.match(none.state.said, /Not on this page: Zed Nobody\./);
  assert.doesNotMatch(none.state.said, /lf-ask/);
  // A name the page has, with a score copied for it, is never offered as someone else's spelling.
  const taken = gradesPage(['Flint, Maya'], `${head}\nMaya Flint\t7\nMaya Flynt\t8`);
  assert.doesNotMatch(taken.state.said, /lf-ask/);
  // The old one-purpose bookmark knows no Lulia to ask.
  const alone = gradesPage(["Rivers, Jae'lyn"], `${head}\nJay'lyn Rivers\t10`, { origin: '__LULIA_ORIGIN__' });
  assert.doesNotMatch(alone.state.said, /lf-ask/);
});

test("Lulia's own key for a name is the bookmark's", () => {
  const pairs = [["Rivers, Jae'lyn", 'Jae’lyn Rivers'], ['Núñez, José', 'Jose Nunez'], ['Stone, Keith', 'Keith Stone III'],
    ['Reed-Powell, Jo', 'jo reed powell'], ["Rivers, Jae'lyn", "Jay'lyn Rivers"], ['Winters, Nicole', 'Nichole Winters'], ['Flint, Maya', 'Flint, May']];
  for (const [onPage, copied] of pairs) {
    const page = gradesPage([onPage], `${head}\n${copied}\t5`);
    assert.equal(page.values()[onPage] === '5', fillKey(onPage) === fillKey(copied), `${onPage} / ${copied}`);
  }
  assert.equal(fillKey("Rivers, Jae'lyn"), 'jaelyn rivers');
});

test('a spelling-check reply cannot fill a class that changed while Lulia was open', () => {
  const page = gradesPage(["Rivers, Jae'lyn"], head + "\nJay'lyn Rivers\t10");
  page.ask.onclick();
  page.changeSubject('Science');
  page.state.listener({ source: page.tab, origin: page.origin, data: { type: 'lulia-optionc-fill', nonce: page.nonce,
    pairs: [["Jay'lyn Rivers", "Rivers, Jae'lyn"]] } });
  assert.equal(page.values()["Rivers, Jae'lyn"], '');
});

test('closing or replacing Fill cancels its spelling handoff before another window can reply', () => {
  for (const end of ['close', 'launch']) {
    const page = gradesPage(["Rivers, Jae'lyn"], head + "\nJay'lyn Rivers\t10");
    page.ask.onclick();
    const stale = page.state.listener;
    page[end]();
    assert.equal(page.state.listener, null, end);
    const reply = (type, extra) => stale({ source: page.tab, origin: page.origin, data: { type, nonce: page.nonce, ...extra } });
    reply('lulia-optionc-ready');
    reply('lulia-optionc-fill', { pairs: [["Jay'lyn Rivers", "Rivers, Jae'lyn"]] });
    assert.equal(page.state.posted.length, 0);
    assert.equal(page.values()["Rivers, Jae'lyn"], '');
  }
});

test('Chrome Fill only uses an explicit paste while a bookmarked assignment can prefill the clipboard', () => {
  const copied = head + '\nMaya Flint\t7';
  const toolbar = gradesPage(['Flint, Maya'], copied, { via: 'extension' });
  assert.equal(toolbar.state.clipboardReads, 0);
  assert.equal(toolbar.values()['Flint, Maya'], '7');
  const bookmark = gradesPage(['Flint, Maya'], copied, { via: 'bookmark' });
  assert.equal(bookmark.state.clipboardReads, 1);
});

test('class and assignment mismatches need independent confirmation on the same selection', () => {
  const open = () => gradesPage(['Flint, Maya'], head + '\nMaya Flint\t7', { subject: 'Science', assignment: 'Atoms' });
  const page = open();
  assert.match(page.state.said, /page looks like.*science/);
  assert.equal(page.values()['Flint, Maya'], '');
  page.review();
  assert.match(page.state.said, /Is this the right assignment/);
  assert.equal(page.values()['Flint, Maya'], '');
  page.review();
  assert.equal(page.values()['Flint, Maya'], '7');

  for (const change of [(p) => p.close(), (p) => p.changeSubject('Biology'), (p) => p.changeAssignmentId('2')]) {
    const stale = open();
    stale.review();
    change(stale);
    stale.review();
    assert.equal(stale.values()['Flint, Maya'], '');
  }
});

test('two copied names with the same key are never filled or offered for spelling correction', () => {
  const copied = head + "\nMāya Flint\t5\nFlint, Maya\t7\nJay'lyn Rivers\t8\nRivers, Jaylyn\t10\nZed Finch\t9";
  const page = gradesPage(['Flint, Maya', "Rivers, Jae'lyn", 'Finch, Zedd'], copied);
  assert.deepEqual(page.shaded(), []);
  assert.match(page.state.said, /copied list/i);
  page.ask.onclick();
  page.state.listener({ source: page.tab, origin: page.origin, data: { type: 'lulia-optionc-ready', nonce: page.nonce } });
  assert.deepEqual(page.state.posted[0].message.missing, ['Zed Finch']);
  assert.ok(!page.state.posted[0].message.page.includes('Flint, Maya'));
});

test('two OptionC rows with the same normalized name still require manual entry', () => {
  const page = gradesPage(['Maya Flint', 'Flint, Maya'], head + '\nMaya Flint\t7');
  assert.deepEqual(page.shaded(), []);
  assert.match(page.state.said, /More than one student here/);
  assert.doesNotMatch(page.state.said, /lf-ask/);
});

test('Reader copy marks rollout state while keeping the original bookmark header intact', () => {
  const cls = {name:'6 Mathematics',subject:'Mathematics',class_id:'class-1'};
  const old = scoresForBookmark(preview, cls, 8);
  assert.equal(scoresForBookmark(preview, cls, 8, false), old.replace(head, head + '\treader-paused'));
  assert.equal(scoresForBookmark(preview, cls, 8, true), old.replace(head, head + '\treader-fill'));
  assert.throws(() => scoresForBookmark({...preview,rows:[{name:'Maya\nFlint',value:'7'}]}, cls, 8, true));
});

test('a matched name on an ungraded roster row still makes a Reader source ambiguous', () => {
  const cls = { name:'6 Mathematics', subject:'Math', class_id:'c' };
  const two = { ...preview, rows:[...preview.rows,{name:'Maya Flint',value:''}] };
  assert.throws(() => scoresForBookmark(two,cls,9,true),/same name/);
  assert.throws(() => scoresForBookmark({ ...preview, rows:[{name:'王小明',value:'0'},{name:'王小明',value:''}] },
    cls,9,true),/same name/);
});
