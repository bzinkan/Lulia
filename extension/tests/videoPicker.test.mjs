import assert from 'node:assert/strict';
import { bundlePicker } from '../reader/bundle-picker.mjs';
import { test } from 'node:test';
import vm from 'node:vm';
import { parseHtml } from './miniDom.mjs';

const picker = new vm.Script(bundlePicker({}));
const first = 'aB9cD-e_fGH';
const second = 'X8YXuvcbgPA';
const watch = 'https://www.youtube.com/watch?v=' + first;
const embed = (id) => '<iframe src="https://www.youtube.com/embed/' + id + '"></iframe>';
const native = '<video src="https://cdn.example/clip.mp4?token=private"></video>';

// Supply only the DOM features used for discovery and local interaction. No media,
// cross-origin frames, network, extension storage or report data are available.
function fixture(href, body = '', head = '<title>Clouds</title>', replies = [{}], highlight = '') {
  const document = parseHtml('<html><head>' + head + '</head><body>' + body + '</body></html>');
  const location = new URL(href);
  const messages = [];
  const elements = [];
  function prepare(node) {
    elements.push(node);
    node.children.forEach(prepare);
    node.getBoundingClientRect = () => ({ width: 360, height: 240 });
    node.querySelectorAll = (tags) => {
      const names = tags.replace('th:not([scope="row"])','th').toUpperCase().split(/,\s*/);
      return node.children.flatMap(child => [
        ...(names.includes(child.tagName) ? [child] : []), ...child.querySelectorAll(tags),
      ]);
    };
    node.closest = (query) => {
      for (let p = node; p; p = p.parentElement) {
        if (query.split(',').includes(p.tagName.toLowerCase())
          || p.getAttribute('aria-hidden') === 'true' || p.getAttribute('inert') != null) return p;
      }
      return null;
    };
  }
  prepare(document.documentElement);
  document.baseURI = href;
  document.head = document.documentElement.children[0];
  document.querySelectorAll = document.documentElement.querySelectorAll;

  if (highlight) {
    const parentElement = document.documentElement.children[1];
    parentElement.isConnected = true;
    const text = { nodeType: 3, parentElement, data: highlight, length: highlight.length };
    const range = { startContainer: text, endContainer: text, commonAncestorContainer: text,
      startOffset: 0, endOffset: text.length, intersectsNode: () => true, cloneRange() { return { ...this }; } };
    document.getSelection = () => ({ rangeCount: 1, isCollapsed: false, getRangeAt: () => range });
    document.createTreeWalker = () => {
      let next = text;
      return { nextNode() { const value = next; next = null; return value; } };
    };
  }
  const controls = [];
  function create(tag) {
    const element = {
      tag, children: [], style: {}, isConnected: false, value: '',
      append(child) { child.isConnected = true; this.children.push(child); },
      attachShadow({ mode }) { assert.equal(mode, 'closed'); return create('shadow'); },
      setAttribute(name, value) { this[name] = value; },
      remove() { this.isConnected = false; },
      focus() { document.activeElement = this; },
      addEventListener(name, listener) { this[name] = listener; },
    };
    controls.push(element);
    return element;
  }
  document.documentElement.append = (host) => { host.isConnected = true; };
  document.createElement = create;
  const chrome = { runtime: { async sendMessage(message) {
    messages.push(structuredClone(message));
    return replies.shift();
  } } };
  // Packaged SVG rendering and fonts are checked in the Chromium smoke test.
  class DOMParser {
    parseFromString() { return { documentElement: create('svg') }; }
  }
  document.importNode = el => el;
  const result = picker.runInNewContext({ document, chrome, location, URL, DOMParser,
    Node: { ELEMENT_NODE: 1, TEXT_NODE: 3 }, NodeFilter: { SHOW_ELEMENT: 1, SHOW_TEXT: 4 } });
  assert.equal(messages.length, 0);
  const get = tag => controls.find(c => c.tag === tag);
  const button = label => controls.find(c => c.tag === 'button' && c['aria-label'] === label);
  const click = (label = 'Worksheet', isTrusted = true) => button(label).click({ isTrusted });
  const choose = index => {
    const select = get('select');
    select.value = String(index);
    select.change({ isTrusted: true });
  };
  return { document, result, messages, location, elements, controls, get, button, click, choose };
}

test('direct YouTube URLs ignore other players and send only the selected ID after trusted consent', async () => {
  for (const url of [watch + '&t=45', 'https://youtu.be/' + first + '?si=never-send',
    'https://m.youtube.com/shorts/' + first, 'https://www.youtube.com/live/' + first,
    'https://www.youtube-nocookie.com/embed/' + first]) {
    const page = fixture(url, embed(second));
    assert.equal(page.result, 'video-ready');
    await page.click('Worksheet', false);
    assert.equal(page.messages.length, 0);
    await page.click('Teaching slides');
    assert.deepEqual(page.messages, [{ type: 'reader-video-select', selection: {
      kind: 'youtube', videoId: first, publisher: 'YouTube', title: 'Clouds', format: 'slide_deck',
    } }]);
    assert.equal(page.get('lulia-video-picker').isConnected, false);
  }
});

test('unrelated links, malformed URLs, hidden, ad and recommendation players leave other Reader tools alone', () => {
  for (const url of [watch + '&v=' + second, watch + '9', 'https://notyoutube.com/watch?v=' + first,
    'https://youtube.com.evil.example/watch?v=' + first, 'https://youtube.com:8080/watch?v=' + first]) {
    assert.equal(fixture(url).result, 'no-video');
  }
  for (const html of ['<a href="' + watch + '">Watch</a>', '<aside>' + embed(first) + '</aside>',
    '<div hidden>' + embed(first) + '</div>', '<div aria-hidden="true">' + native + '</div>',
    '<iframe src="https://youtube.com.evil.example/embed/' + first + '"></iframe>',
    '<iframe src="https://evil.example/ad" data-src="' + watch + '"></iframe>',
    '<script>window.fake = "' + watch + '"</script>']) {
    const page = fixture('https://teacher.example/biology', html);
    assert.equal(page.result, 'no-video');
    assert.equal(page.controls.length, 0);
  }
});

test('multiple visible players offer one choice per clip and require a selection', async () => {
  const page = fixture('https://thecrashcourse.com/lesson/', embed(first) + embed(first)
    + '<iframe src="about:blank" data-lazy-src="//www.youtube-nocookie.com/embed/' + second + '"></iframe>');
  assert.equal(page.button('Worksheet').disabled, true);
  assert.equal(page.get('select').children.length, 3);
  await page.click();
  assert.equal(page.messages.length, 0);
  page.choose(1);
  await page.click();
  assert.equal(page.messages[0].selection.videoId, second);
  assert.equal(page.messages[0].selection.format, 'worksheet');
});

test('PBS, PBS KIDS, NASA+, National Geographic and Vimeo send public titles only', async () => {
  for (const [url, publisher] of [
    ['https://www.pbs.org/video/the-clouds/', 'PBS'],
    ['https://pbskids.org/videos/watch/clouds', 'PBS KIDS'],
    ['https://plus.nasa.gov/video/clouds/', 'NASA'],
    ['https://education.nationalgeographic.org/resource/clouds/', 'National Geographic'],
    ['https://vimeo.com/1234567', 'Vimeo'],
  ]) {
    const page = fixture(url + '?tracking=secret', native);
    await page.click();
    assert.deepEqual(page.messages[0].selection, { title: 'Clouds', publisher, kind: 'lookup', format: 'worksheet' });
  }
  const creator = fixture('https://science.example/page',
    '<iframe title="Cloud patterns" src="https://player.vimeo.com/video/23456?h=secret"></iframe>');
  await creator.click();
  assert.deepEqual(creator.messages[0].selection, {
    kind: 'lookup', title: 'Cloud patterns', publisher: 'Vimeo', format: 'worksheet',
  });
});

test('an independent creator’s head metadata identifies a deferred player, never outranking a visible one', async () => {
  const metadata = '<meta property="og:title" content="Atmosphere">'
    + '<meta property="og:video" content="' + watch + '">';
  const url = 'https://earth.example/films';
  const deferred = fixture(url, '', metadata);
  await deferred.click();
  assert.equal(deferred.messages[0].selection.videoId, first);
  const loaded = fixture(url, embed(second), metadata);
  await loaded.click();
  assert.equal(loaded.messages[0].selection.videoId, second);
  const creator = fixture(url, native, metadata);
  await creator.click();
  assert.deepEqual(creator.messages[0].selection, {
    kind: 'lookup', title: 'Atmosphere', publisher: 'Independent video', format: 'worksheet',
  });
});

test('deferred players identify one exact video, including when a matching iframe has loaded', async () => {
  for (const [tag, key] of [['lite-youtube', 'videoid'], ['amp-youtube', 'data-videoid'], ['youtube-player', 'video-id']]) {
    const player = '<' + tag + ' ' + key + '="' + first + '"></' + tag + '>';
    const page = fixture('https://earth.example/ocean', player);
    await page.click();
    assert.equal(page.messages[0].selection.videoId, first);
    const loaded = fixture('https://earth.example/ocean', player + embed(first));
    assert.equal(loaded.get('select'), undefined);
    assert.equal(fixture('https://earth.example/ocean', player.replace(first, 'bad')).result, 'no-video');
  }
});

test('one declared VideoObject can identify a creator’s clip, without sending other fields', async () => {
  const item = { '@type': 'VideoObject', name: 'Ocean life', embedUrl: watch, description: 'private' };
  const schema = data => '<script type="application/ld+json">' + JSON.stringify(data) + '</script>';
  const site = 'https://earth.example/ocean';
  const page = fixture(site, schema({ '@graph': [item] }));
  await page.click();
  assert.deepEqual(page.messages[0].selection, {
    kind: 'youtube', videoId: first, title: 'Ocean life', publisher: 'YouTube', format: 'worksheet',
  });
  assert.equal(fixture(site, schema([item, item])).result, 'no-video');
  assert.equal(fixture(site, schema({ ...item, '@type': 'Article' })).result, 'no-video');
  const unnamed = fixture(site, native);
  await unnamed.click();
  assert.deepEqual(unnamed.messages[0].selection, {
    kind: 'lookup', title: '', publisher: 'Independent video', format: 'worksheet',
  });
});

test('Crash Course and SciShow Kids use their explicit YouTube player without page text', async () => {
  for (const [host, publisher] of [['thecrashcourse.com', 'Crash Course'], ['scishow.com', 'SciShow']]) {
    const page = fixture('https://' + host + '/kids', '<iframe data-src="' + watch + '"></iframe>');
    await page.click();
    assert.deepEqual(page.messages[0].selection, {
      kind: 'youtube', videoId: first, publisher, title: 'YouTube video', format: 'worksheet',
    });
  }
});

test('TED-Ed, Amoeba Sisters and Khan Academy allow the teacher to supply their own topic only', async () => {
  for (const [url, publisher] of [
    ['https://ed.ted.com/lessons/earth', 'TED-Ed'],
    ['https://www.amoebasisters.com/our-videos.html', 'Amoeba Sisters'],
    ['https://www.khanacademy.org/science/v/earth', 'Khan Academy'],
  ]) {
    const page = fixture(url, embed(first), '<title>Do not send</title>');
    await page.click();
    assert.deepEqual(page.messages[0].selection, {
      kind: 'topic', title: 'Your own topic', publisher, format: 'worksheet',
    });
  }
});

test('SVS requires an official numeric page and public captions for the one video', async () => {
  const url = 'https://svs.gsfc.nasa.gov/12345/';
  const captions = '<video><track kind="captions" src="/vis/clouds.vtt"></video>';
  const downloadable = native + '<a href="/vis/clouds.vtt">Captions</a>';
  for (const body of [captions, downloadable]) {
    const page = fixture(url, body);
    await page.click();
    assert.deepEqual(page.messages[0].selection, {
      kind: 'nasa', title: 'Clouds', nasaId: '12345', publisher: 'NASA', format: 'worksheet',
    });
  }
  for (const [href, body] of [[url, native], [url, captions.replace('/vis/', 'https://cdn.example/')],
    ['https://svs.gsfc.nasa.gov/gallery/', captions]]) {
    const page = fixture(href, body);
    await page.click();
    assert.equal(page.messages[0].selection.kind, 'lookup');
  }
  const multi = fixture(url, captions.replace('<video>', '<video title="Air">') + embed(second));
  multi.choose(0);
  await multi.click();
  assert.equal(multi.messages[0].selection.kind, 'lookup');
});

test('sensitive pages reveal no student, player, link or title data', async () => {
  for (const host of ['classroom.google.com', 'school.instructure.com', 'teacher.local', '127.0.0.1',
    'localhost', 'district.example/students', 'private.example']) {
    const page = fixture('https://' + host + '/report', native + embed(first), '<title>Student Name A+</title>');
    await page.click();
    assert.deepEqual(page.messages[0].selection, {
      kind: 'topic', publisher: 'Private page', title: 'Your own topic', format: 'worksheet',
    });
  }
  for (const bad of ['https://school.example/students/secret', 'abc@example.org', 'www.example.org']) {
    const page = fixture('https://pbs.org/video/sample', native, '<title>' + bad + '</title>');
    await page.click();
    assert.equal(page.messages[0].selection.kind, 'topic');
  }
});

test('a changed source, changed page, detached picker or stale selection sends nothing', async () => {
  const url = 'https://film.example/watch';
  for (const update of [
    page => { page.location.hash = '#other'; },
    page => { page.elements.find(el => el.tagName === 'IFRAME').attributes.src = watch.replace(first, second); },
    page => { page.elements.find(el => el.tagName === 'IFRAME').attributes.hidden = ''; },
    page => { page.get('lulia-video-picker').remove(); },
  ]) {
    const page = fixture(url, embed(first));
    update(page);
    await page.click();
    assert.equal(page.messages.length, 0);
  }
  const page = fixture(url, native);
  page.elements.find(el => el.tagName === 'VIDEO').attributes.src = 'next.mp4';
  await page.click();
  assert.equal(page.messages.length, 0);
});

test('the classroom cards use the short NASA title and describe both outputs', async () => {
  const page = fixture('https://svs.gsfc.nasa.gov/14527/',
    '<video><track kind="captions" src="/vis/eclipse.vtt"></video>',
    '<title>NASA Scientific Visualization Studio | The Moon and the 2024 Total Solar Eclipse</title>');
  assert.equal(page.get('h2').textContent, 'The Moon and the 2024 Total Solar Eclipse');
  assert.equal(page.get('small').children.at(-1).textContent, 'NASA captions');
  assert.equal(page.button('Worksheet').children.at(-1).textContent, 'With answer key');
  assert.equal(page.button('Teaching slides').children.at(-1).textContent, 'With questions');
  assert.equal(page.button('Change source')['aria-expanded'], 'false');
  await page.click('Teaching slides');
  assert.equal(page.messages[0].selection.format, 'slide_deck');
  assert.equal(page.messages[0].selection.nasaId, '14527');
});

test('Escape closes Change source before closing Reader and never forwards anything', async () => {
  const page = fixture(watch);
  const escape = () => page.get('section').keydown({ key: 'Escape', isTrusted: true, stopPropagation() {} });
  await page.click('Change source', false);
  assert.equal(page.button('Read a score table'), undefined);
  assert.equal(page.messages.length, 0);
  await page.click('Change source');
  assert.equal(page.button('Change source')['aria-expanded'], 'true');
  escape();
  assert.equal(page.button('Change source')['aria-expanded'], 'false');
  assert.equal(page.get('lulia-video-picker').isConnected, true);
  escape();
  assert.equal(page.get('lulia-video-picker').isConnected, false);
  assert.equal(page.messages.length, 0);
});

test('close and score actions never include video data, errors permit a retry', async () => {
  const canceled = fixture(watch);
  await canceled.click('Close');
  assert.equal(canceled.messages.length, 0);
  assert.equal(canceled.get('lulia-video-picker').isConnected, false);
  const page = fixture('https://teacher.example/report', '<table><tr><th>Student</th><th>Score</th></tr><tr><td>Alex</td><td>75%</td></tr></table>' + embed(first), '', [{ error: 'No table found.' }, {}]);
  await page.click('Import scores');
  assert.deepEqual(page.messages, [{ type: 'reader-video-scores', action: 'import_scores' }]);
  assert.equal(page.controls.find(el => el.role === 'alert').textContent, 'No table found.');
  const inFlight = page.click('Import scores');
  await page.click('Import scores');
  await inFlight;
  assert.equal(page.messages.length, 2);
  assert.equal(page.get('lulia-video-picker').isConnected, false);
});

test('only a usable SVS VTT track or download indicates a captioned public video', async () => {
  const url = 'https://svs.gsfc.nasa.gov/12345/';
  const link = '<a href="http://svs.gsfc.nasa.gov/vis/clouds.vtt">English</a>';
  const page = fixture(url, link);
  await page.click();
  assert.equal(page.messages[0].selection.kind, 'nasa');
  for (const bad of [
    '<track src="https://not.nasa.gov/vis/clouds.vtt" kind="captions">',
    '<track src="/vis/clouds.srt" kind="subtitles">',
    '<track src="/vis/clouds.vtt" kind="subtitles" srclang="fr">',
  ]) {
    const fallback = fixture(url, '<video>' + bad + '</video>');
    await fallback.click();
    assert.equal(fallback.messages[0].selection.kind, 'lookup');
  }
});

test('private credentials stay local and long human labels fit the transfer limit', async () => {
  const site = 'https://www.pbs.org/video/clouds/';
  for (const label of ['Clouds?token=abc', 'Clouds password=abc', 'Clouds //internal/secret', 'Clouds &amp;auth=abc']) {
    const page = fixture(site, native, '<title>' + label + '</title>');
    await page.click();
    assert.equal(page.messages[0].selection.kind, 'topic');
  }
  const page = fixture(site, native, '<title>Clouds ' + '🌦'.repeat(100) + '</title>');
  await page.click();
  const { title } = page.messages[0].selection;
  assert.equal(title.length, 179);
  assert.ok(title.endsWith('🌦'));
});

test('selections expire if a nested source or public player metadata changes', async () => {
  for (const [body, head, tag, property] of [
    ['<video><source src="/clouds.mp4"></video>', '<title>Clouds</title>', 'SOURCE', 'src'],
    ['', '<meta property="og:video" content="/clouds.mp4"><title>Clouds</title>', 'META', 'content'],
  ]) {
    const page = fixture('https://www.pbs.org/video/clouds/', body, head);
    page.elements.find(el => el.tagName === tag).attributes[property] = '/other.mp4';
    await page.click();
    assert.equal(page.messages.length, 0);
  }
});

test('YouTube playlists and channel placeholders never become single-video IDs', () => {
  for (const path of ['videoseries?list=PLabc', 'live_stream?channel=UCabc']) {
    assert.equal(fixture('https://www.youtube.com/embed/' + path).result, 'no-video');
    const page = fixture('https://example.org/', '<iframe src="https://www.youtube.com/embed/' + path + '"></iframe>');
    assert.equal(page.result, 'no-video');
  }
});

test('page-specific video declarations can open a topic without transferring restricted metadata', async () => {
  for (const host of ['www.amoebasisters.com', 'www.khanacademy.org', 'ed.ted.com', 'scishow.com']) {
    const page = fixture('https://' + host + '/lesson', '',
      '<meta property="og:video" content="' + watch + '"><meta property="og:title" content="No transfer">');
    await page.click();
    assert.equal(page.messages[0].selection.kind, 'topic');
    assert.equal(page.messages[0].selection.title, 'Your own topic');
    assert.ok(!('videoId' in page.messages[0].selection));
  }
  const page = fixture('https://earth.example/ocean', '',
    '<meta property="og:type" content="video.other"><meta property="og:title" content="The sea">');
  await page.click();
  assert.equal(page.messages[0].selection.kind, 'lookup');
  assert.equal(page.messages[0].selection.title, 'The sea');
});

test('the video quiz card passes only the chosen clip and quiz format', async () => {
  const page = fixture(watch);
  await page.click('Quiz');
  assert.deepEqual(page.messages[0].selection, { kind: 'youtube', videoId: first, publisher: 'YouTube', title: 'Clouds', format: 'quiz_test' });
});

test('an open video picker stops when the page becomes a sign-in screen or report', async () => {
  const signIn = fixture('https://earth.example/moon', embed(first));
  signIn.document.querySelector = sel => sel.includes('password') ? {} : null;
  await signIn.click();
  assert.equal(signIn.messages.length, 0);
  const report = fixture('https://earth.example/moon', embed(first) + '<table hidden><tr><th>Student</th></tr></table>');
  delete report.elements.find(el => el.tagName === 'TABLE').attributes.hidden;
  await report.click();
  assert.equal(report.messages.length, 0);
});

test('ambiguous report headings take precedence over a video on an ordinary URL', () => {
  for (const label of ['Name','Full Name','Surname','Student ID']) {
    const page = fixture('https://earth.example/one', embed(first) + '<table><tr><th>' + label + '</th><th>Fractions</th></tr></table>');
    assert.equal(page.button('Who needs support?'), undefined, label);
    assert.equal(page.button('Worksheet'), undefined);
  }
});

test('a reviewed highlight survives a focus-cleared selection only on a still-eligible page', async () => {
  for (const state of ['same', 'password', 'report', 'pdf']) {
    const page = fixture('https://earth.example/text', '<table hidden><tr><th>Name</th></tr></table>',
      undefined, [{}], 'Water evaporates.');
    await page.click('Explain');
    page.document.getSelection = () => ({rangeCount:0, isCollapsed:true});
    if (state === 'password') page.document.querySelector = sel => sel.includes('password') ? {} : null;
    if (state === 'report') delete page.elements.find(el => el.tagName === 'TABLE').attributes.hidden;
    if (state === 'pdf') page.document.contentType = 'application/pdf';
    await page.click('Review in Lulia');
    if (state === 'same') assert.equal(page.messages[0].selection.blocks[0].text, 'Water evaporates.');
    else assert.equal(page.messages.length, 0, state);
  }
});

test('OptionC recognizes the directory and empty gradebook without treating enrollment as grades', () => {
  const classes = '<table><tr><th>Class Name</th><th>Teacher</th><th>Enrollment</th></tr></table>';
  for (const path of ['/view-myclass', '/gradebook', '/assignment-grades', '/reports']) {
    const page = fixture('https://nextgensms.optionc.com' + path, classes);
    assert.equal(page.result, 'video-ready', path);
    for (const label of ['Read a score table', 'Import scores', 'Fill grades', 'Review in Lulia']) {
      assert.equal(page.button(label), undefined);
    }
    if (path === '/view-myclass') assert.equal(page.get('a').href, 'https://nextgensms.optionc.com/gradebook');
    if (path === '/gradebook') assert.match(page.controls.find(c => c.tag === 'p' && !c.role).textContent, /All Assignments.*class.*Go/);
  }
});

test('vendor help and safe local guidance outrank lookalike reports', () => {
  const dummy = '<table><tr><th>Student</th><th>Score</th></tr></table>';
  for (const site of ['www.ixl.com', 'www.hmhco.com', 'school.optionc.com']) {
    const page = fixture('https://' + site + '/home', dummy + embed(first));
    assert.equal(page.result, 'video-ready');
    assert.equal(page.button('Import scores'), undefined);
    assert.equal(page.button('Worksheet'), undefined);
    assert.equal(page.button('Read a score table'), undefined);
  }
  for (const headings of [['Name', 'Phone'], ['Teacher', 'Enrollment'], ['Student','Attendance'], ['Room', 'Time']]) {
    const page = fixture('https://teacher.example/reports', '<table><tr>' + headings.map(h=>'<th>'+h+'</th>').join('') + '</tr></table>');
    assert.equal(page.button('Import scores'), undefined);
    assert.equal(page.button('Read a score table'), undefined);
  }
});

test('HMH lesson save is visible without opening another menu', async () => {
  const page = fixture('https://www.hmhco.com/ui/#/allResources/SCI/pCID/' + '1'.repeat(32));
  await page.click('Save this lesson');
  assert.deepEqual(page.messages, [{type:'reader-vendor', action:'hmh'}]);
});

test('a report needs a student heading and score evidence together, with visible data', () => {
  const page = (label, value, path = 'class') => fixture('https://teacher.example/' + path,
    '<table><tr><th>Student</th><th>' + label + '</th></tr>' +
    (value ? '<tr><td>Alex</td><td>' + value + '</td></tr>' : '') + '</table>');
  for (const label of ['Homeroom', 'Gender', 'Locker', 'DOB', 'Phone', 'Email', 'Enrollment', 'Grade level']) {
    assert.equal(page(label, '123', 'results').button('Import scores'), undefined, label);
  }
  assert.equal(page('Quiz', '').button('Import scores'), undefined);
  assert.equal(page('Building', '2').button('Import scores'), undefined);
  assert.ok(page('Exit ticket', '0').button('Import scores'));
  assert.ok(page('Practice', '0').button('Import scores'));
  assert.ok(page('Fractions', '85%').button('Import scores'));
  assert.ok(page('Fractions', '8/10').button('Import scores'));
  assert.ok(page('Fractions', '8', 'results').button('Import scores'));
  const unrelated = fixture('https://teacher.example/report', '<table><tr><th>Student</th></tr></table>' +
    '<table><tr><th>Score</th></tr><tr><td>80%</td></tr></table>');
  assert.equal(unrelated.button('Import scores'), undefined);
});

test('HMH program import remains available from the teacher home page', async () => {
  for (const path of ['/ui/', '/ui/#/home', '/ui/#/discover']) {
    const page = fixture('https://www.hmhco.com' + path);
    await page.click('Import lessons');
    assert.deepEqual(page.messages, [{type:'reader-vendor', action:'hmh'}]);
  }
});
