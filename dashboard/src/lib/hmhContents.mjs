// HMH Ed contents through the one 🟧 Lulia bookmark (Phase 106; Phase 107 does the clicking). Brian teaches from HMH
// Into Math and Into Science, which he reaches through Clever, and finds HMH hard to get around. Clicked anywhere in
// HMH Ed, the bookmark opens Lulia's Add from HMH and does what Lulia asks there, one HMH screen at a time:
//  - "programs": the programs in HMH's own program menu;
//  - "program": choose a program in that menu (Discover);
//  - "tile": open a module (or a Science discipline) and read its lessons: number, title, HMH link;
//  - "lesson": open a lesson and read its I Can line and the standards HMH shows behind its own Show Standards.
// It only opens Discover and lesson pages and presses only the program menu, module tiles and Show Standards, which
// show things and change nothing. It reads nothing else (no lesson text, student book, classes or Reports), asks
// HMH's server for nothing, and stops when the teacher clicks its note. What it reads goes only to the Lulia window
// it opened. Lulia decides what to read (what each class's calendar needs next), so that can change without a new
// bookmark; the bookmark only knows how to do these four things.

import { classGrades, classKind, misfit } from './classFit.mjs';

export const HMH_ORIGIN = /^https:\/\/(?:www\.)?hmhco\.com$/;
export const HMH_DISCOVER_URL = 'https://www.hmhco.com/ui/#/discover';
export const HMH_ICON = 'https://www.hmhco.com/favicon.ico';
export const READY = 'lulia-hmh-ready';
export const READING = 'lulia-hmh-reading';
export const HELLO = 'lulia-hmh-hello';
export const DO = 'lulia-hmh-do';
export const DONE = 'lulia-hmh-done';
export const FINISHED = 'lulia-hmh-finished';
export const STOPPED = 'lulia-hmh-stopped';
// Phase 108: the bookmark asks "are you there?" until Lulia says ready. Lulia may already be open from another HMH tab
// (the eBook opens in its own tab), and then its ready goes to that tab; the ping tells it which tab is asking now.
export const PING = 'lulia-hmh-ping';
export const LESSON_PATH = /^https:\/\/www\.hmhco\.com\/ui\/#\/allResources\/[A-Za-z0-9_-]+\/pCID\/[A-F0-9]{32}$/;

// Runs on HMH's page when the bookmark is clicked. Every statement ends in a semicolon and there are no line
// comments, because the bookmark's address is this code on one line. The Lulia window is opened at once (a window
// opened later is stopped as a pop-up). HMH Ed is one page whose address changes after the #, so the bookmark keeps
// running while it moves through HMH's screens; each step waits for the screen it asked for, a quarter second at a time.
export const HMH_READER_SOURCE = String.raw`function luliaHmh(openLulia) {
  var LULIA = '__LULIA_ORIGIN__';
  var VERSION = Number('__LULIA_VERSION__') || 0;
  var say = function (m) { window.alert('Lulia: ' + m); };
  var BOOK = location.pathname.match(/^\/content\/(.+?)\/epub\/([A-Za-z0-9_.-]+)\/?$/);
  if (!/(^|\.)hmhco\.com$/.test(location.hostname) || (!BOOK && location.pathname.indexOf('/ui') !== 0)) {
    say('Open HMH Ed (through Clever), then click Lulia again.');
    return;
  }
  var DISCOVER = /^#\/discover\/([A-Za-z0-9_-]+)\/?$/;
  var LESSONPAGE = /^#\/allResources\/([A-Za-z0-9_-]+)\/pCID\/([A-Fa-f0-9]{32})\/?$/;
  var UNIT = /^(Module|Unit|Chapter|Topic)\s*(\d+)\s*:?\s*(.*)$/i;
  var LESSON = /^Lesson\s*(\d+)\s*:?\s*(.*)$/i;
  var clean = function (t) { return String(t || '').replace(/\s+/g, ' ').trim(); };
  var leaves = function (el) {
    return Array.prototype.filter.call(el.querySelectorAll('*'), function (x) { return x.children.length === 0 && clean(x.textContent); })
      .map(function (x) { return { el: x, text: clean(x.textContent) }; });
  };
  var later = function (test, done, limit) {
    var n = 0;
    var tick = function () {
      if (stopped) { return; }
      var v = null;
      try { v = test(); } catch (x) { v = null; }
      if (v) { done(v); return; }
      n += 1;
      if (n > (limit || 40)) { done(null); return; }
      setTimeout(tick, 250);
    };
    tick();
  };
  var heading = function () { return clean(((document.querySelector('main') || document).querySelector('h1') || {}).textContent); };
  var base = function (id, name) { return { kind: 'lulia-hmh-reading', version: 1, publisher: 'hmh', program: { id: id, name: name }, group: null, lessons: [], lesson: null }; };
  var readModule = function () {
    var m = (location.hash || '').match(DISCOVER);
    var main = document.querySelector('main');
    if (!m || !main) { return null; }
    var reading = base(m[1], heading());
    var unit = { label: '', name: '' };
    var heads = main.querySelectorAll('h3, h4');
    for (var i = 0; i < heads.length; i++) {
      var parts = leaves(heads[i]).map(function (x) { return x.text; });
      var whole = parts.length > 1 && /^(Module|Unit|Chapter|Topic|Discipline|Lesson)\s*\d+$/i.test(parts[0]) ? parts[0] + ': ' + parts.slice(1).join(' ') : clean(heads[i].textContent);
      if (heads[i].tagName === 'H3') {
        var u = whole.match(UNIT);
        if (u) { unit = { label: u[1] + ' ' + u[2], name: clean(u[3]) }; }
        else if (/^Discipline\s*\d+/i.test(whole)) { reading.group = whole; }
        continue;
      }
      var l = whole.match(LESSON);
      var item = l && (heads[i].closest('li') || heads[i].parentElement);
      var link = item && item.querySelector('a[href*="/pCID/"]');
      var ref = link && (link.getAttribute('href') || '').match(/pCID\/([A-Fa-f0-9]{32})/);
      if (ref) { reading.lessons.push({ unit_label: unit.label, unit_name: unit.name, label: 'Lesson ' + l[1], title: clean(l[2]), ref: ref[1] }); }
    }
    return reading.lessons.length ? reading : null;
  };
  var lessonPanel = function () {
    return Array.prototype.filter.call(document.querySelectorAll('aside, [role="complementary"]'), function (x) { return /Lesson information/i.test(x.textContent); })[0] || null;
  };
  var panelTitle = function (p) { return p ? clean((p.querySelector('h2') || {}).textContent) : ''; };
  var codesIn = function (panel) {
    var all = leaves(panel);
    var start = -1;
    for (var j = 0; j < all.length; j++) { if (/Learning Standards/i.test(all[j].text)) { start = j; } }
    if (start < 0) { return []; }
    return all.slice(start + 1).map(function (x) { return x.text; }).filter(function (t) { return /^[A-Za-z0-9]+(\.[A-Za-z0-9-]+){2,}$/.test(t); });
  };
  var readLesson = function (done) {
    var m = (location.hash || '').match(LESSONPAGE);
    var panel = lessonPanel();
    if (!m || !panel) { done(null); return; }
    var bits = leaves(panel);
    var path = (bits.filter(function (x) { return x.text.indexOf(' / ') > 0; })[0] || {}).text || '';
    var steps = path.split(' / ');
    var reading = base(m[1], clean(steps[0]));
    var um = clean(steps.filter(function (s) { return UNIT.test(clean(s)); }).slice(-1)[0] || '').match(UNIT);
    reading.group = clean(steps.filter(function (s) { return /^Discipline\s*\d+/i.test(clean(s)); })[0] || '') || null;
    var lm = panelTitle(panel).match(LESSON);
    if (!lm) { done(null); return; }
    var icanAt = -1;
    for (var j = 0; j < bits.length; j++) { if (/^I Can Objective$/i.test(bits[j].text)) { icanAt = j; break; } }
    var ican = '';
    for (var k = icanAt + 1; icanAt >= 0 && k < bits.length; k++) { if (bits[k].el.tagName === 'LI') { ican = bits[k].text; break; } if (bits[k].el.tagName === 'B') { break; } }
    reading.lesson = { ref: m[2], unit_label: um ? um[1] + ' ' + um[2] : '', unit_name: um ? clean(um[3]) : '',
      label: 'Lesson ' + lm[1], title: clean(lm[2]), i_can: ican, standards: [], standards_shown: false };
    if (!codesIn(panel).length) {
      var show = Array.prototype.filter.call(panel.querySelectorAll('button'), function (b) { return /show standards/i.test(b.getAttribute('aria-label') || b.textContent); })[0];
      if (show) { show.click(); }
    }
    later(function () { var c = codesIn(panel); return c.length ? c : null; }, function (codes) {
      reading.lesson.standards = codes || [];
      reading.lesson.standards_shown = !!codes;
      var heads3 = Array.prototype.slice.call(document.querySelectorAll('h3'));
      reading.lesson.pieces = Array.prototype.map.call(document.querySelectorAll('[role="row"].MuiDataGrid-row'), function (r) {
        var cells = Array.prototype.map.call(r.querySelectorAll('[role="gridcell"]'), function (c) { return clean(c.textContent); })
          .filter(function (t) { return t && !/^Add To My Favou?rites$/i.test(t); });
        var group = '';
        heads3.forEach(function (h) { if (h.compareDocumentPosition(r) & 4) { group = clean(h.textContent); } });
        return cells.length > 1 ? { group: group, title: cells[0].replace(/Add To My Favou?rites$/i, ''), component: cells[1] } : null;
      }).filter(function (p) { return p; }).slice(0, 40);
      done(reading);
    }, 24);
  };
  var stopped = false;
  var lastTurn = null;
  function stop() {
    stopped = true;
    if (lastTurn && location.hash === lastTurn) { location.hash = start; }
    lastTurn = null;
  }
  var note = function (m) {
    var d = document.getElementById('lulia-hmh-note');
    if (!d) {
      d = document.createElement('div');
      d.id = 'lulia-hmh-note';
      d.setAttribute('role', 'status');
      d.title = 'Click to stop Lulia here';
      d.style.cssText = 'position:fixed;right:16px;bottom:16px;z-index:2147483647;max-width:340px;background:#fff;border:2px solid #D86C52;border-radius:12px;padding:12px 14px;font:14px/1.4 sans-serif;color:#3b2f27;box-shadow:0 6px 24px rgba(0,0,0,.18);cursor:pointer';
      document.body.appendChild(d);
    }
    d.onclick = function () { stop(); d.remove(); post({ type: 'lulia-hmh-stopped' }); };
    d.textContent = m;
  };
  var menuButton = function () { return document.querySelector('[aria-label="Open Program Dropdown Menu and Select a Program"]'); };
  var menuItems = function () {
    return Array.prototype.filter.call(document.querySelectorAll('[role="menuitem"]'), function (x) {
      return clean(x.textContent) && !/Mui-disabled/.test(x.className) && !/:$/.test(clean(x.textContent));
    });
  };
  var closeMenu = function () {
    var key = { key: 'Escape', code: 'Escape', bubbles: true };
    (document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', key));
    var backdrop = document.querySelector('.MuiBackdrop-root');
    if (backdrop) { backdrop.click(); }
  };
  var toDiscover = function (done) {
    if (DISCOVER.test(location.hash || '') && menuButton()) { done(true); return; }
    location.hash = '#/discover';
    later(function () { return DISCOVER.test(location.hash || '') && menuButton() && heading(); }, done, 60);
  };
  var openMenu = function (done) {
    var b = menuButton();
    if (!b) { done(null); return; }
    b.click();
    later(function () { var items = menuItems(); return items.length ? items : null; }, done, 20);
  };
  var tiles = function () {
    return Array.prototype.filter.call(document.querySelectorAll('[role="group"]'), function (g) { return /of \d+/.test(g.getAttribute('aria-label') || ''); })
      .map(function (g) { return clean(g.textContent).replace(/^Last Viewed\s*/i, ''); });
  };
  var here = function () { var m = (location.hash || '').match(DISCOVER); return { id: m ? m[1] : '', name: m ? heading() : '' }; };
  var commands = {
    programs: function (args, done) {
      toDiscover(function (ok) {
        if (!ok) { done({ error: 'discover' }); return; }
        openMenu(function (items) {
          var names = (items || []).map(function (x) { return clean(x.textContent); });
          closeMenu();
          done({ programs: names, current: here() });
        });
      });
    },
    program: function (args, done) {
      var want = clean(args.name);
      var tried = 0;
      var attempt = function () {
        if (heading() === want && DISCOVER.test(location.hash || '')) { done({ program: here(), tiles: tiles() }); return; }
        openMenu(function (items) {
          var hit = (items || []).filter(function (x) { return clean(x.textContent) === want; })[0];
          if (hit) {
            hit.click();
            later(function () { return heading() === want && DISCOVER.test(location.hash || ''); }, function (fine) {
              if (fine) { later(function () { return tiles().length > 1 ? true : null; }, function () { done({ program: here(), tiles: tiles() }); }, 20); }
              else { done({ error: 'program' }); }
            }, 60);
            return;
          }
          var math = /math|algebra/i.test(want);
          var other = (items || []).filter(function (x) { return /math|algebra/i.test(clean(x.textContent)) === math && clean(x.textContent) !== heading(); })[0];
          if (other && tried < 1) {
            tried += 1;
            var name = clean(other.textContent);
            other.click();
            later(function () { return heading() === name; }, function () { attempt(); }, 60);
            return;
          }
          closeMenu();
          done({ error: 'program' });
        });
      };
      toDiscover(function (ok) { if (ok) { attempt(); } else { done({ error: 'discover' }); } });
    },
    tile: function (args, done) {
      var label = clean(args.label);
      if (!/^(Module|Unit|Discipline)\s*\d+$/i.test(label)) { done({ error: 'tile' }); return; }
      var group = Array.prototype.filter.call(document.querySelectorAll('[role="group"]'), function (g) {
        var t = clean(g.textContent).replace(/^Last Viewed\s*/i, '');
        return /of \d+/.test(g.getAttribute('aria-label') || '') && t.indexOf(label) === 0 && !/\d/.test(t.charAt(label.length));
      })[0];
      if (!group) { done({ error: 'tile' }); return; }
      (group.querySelector('button, a, [role="button"]') || group).click();
      later(function () {
        var r = readModule();
        return r && (r.lessons[0].unit_label === label || (r.group || '').indexOf(label + ':') === 0) ? r : null;
      }, function (r) { done(r ? { reading: r } : { error: 'lessons' }); }, 40);
    },
    lesson: function (args, done) {
      if (!/^[A-Za-z0-9_-]+$/.test(args.program || '') || !/^[A-Fa-f0-9]{32}$/.test(args.ref || '')) { done({ error: 'lesson' }); return; }
      var same = (location.hash || '').toUpperCase().indexOf(String(args.ref).toUpperCase()) > 0;
      var old = panelTitle(lessonPanel());
      location.hash = '#/allResources/' + args.program + '/pCID/' + args.ref;
      later(function () {
        var p = lessonPanel();
        var t = panelTitle(p);
        return p && t && (same || t !== old) && LESSONPAGE.test(location.hash || '') ? p : null;
      }, function (p) { if (!p) { done({ error: 'lesson' }); return; } readLesson(function (r) { done(r ? { reading: r } : { error: 'lesson' }); }); }, 60);
    }
  };
  if (typeof window.luliaHmhStop === 'function') { window.luliaHmhStop(); }
  window.luliaHmhStop = function () { stop(); };
  var start = location.hash;
  var w = (openLulia || window.open.bind(window))(LULIA + '/curriculum/hmh', 'lulia-hmh');
  if (!w) {
    if (!openLulia) { say('Your browser stopped Lulia opening. Allow pop-ups for hmhco.com, then click again.'); }
    return;
  }
  var post = function (m) { try { w.postMessage(m, LULIA); } catch (x) { stop(); } };
  note('Opening Lulia...');
  var ready = false;
  var initial = null;
  var gathered = false;
  var hello = function () {
    if (!ready || !gathered) { return; }
    post({ type: 'lulia-hmh-hello', version: 3, bookmark: VERSION, via: '__LULIA_VIA__', reading: initial, at: here() });
  };
  var hear = function (e) {
    if (e.origin !== LULIA || e.source !== w || !e.data) { return; }
    if (stopped) { return; }
    if (e.data.type === 'lulia-hmh-ready') { if (!ready) { ready = true; hello(); } return; }
    if (e.data.type === 'lulia-hmh-do' && !stopped && commands[e.data.cmd]) {
      if (e.data.say) { note(String(e.data.say).slice(0, 200) + ' (click here to stop)'); }
      commands[e.data.cmd](e.data.args || {}, function (result) { post({ type: 'lulia-hmh-done', id: e.data.id, result: result }); });
      return;
    }
    if (e.data.type === 'lulia-hmh-finished') { note(String(e.data.say || 'Lulia has what it needs.').slice(0, 300)); stopped = true; }
  };
  window.addEventListener('message', hear);
  setTimeout(function () { stop(); window.removeEventListener('message', hear); }, 1200000);
  var pings = 0;
  var ping = function () { if (ready || stopped || pings >= 60) { return; } pings += 1; post({ type: 'lulia-hmh-ping' }); setTimeout(ping, 1000); };
  setTimeout(ping, 1000);
  if (BOOK) {
    var title = clean(document.title.replace(/^page\w*\s*-\s*/i, ''));
    var pages = [];
    var seen = {};
    var n = 1;
    var misses = 0;
    var frameText = function (f) { try { return f.contentDocument && f.contentDocument.body ? clean(f.contentDocument.body.innerText) : ''; } catch (x) { return ''; } };
    var readFrames = function () {
      Array.prototype.forEach.call(document.querySelectorAll('iframe'), function (f) {
        var src = (f.getAttribute('src') || '').split('/').pop();
        var text = frameText(f);
        if (!/^pagefm\d+\.xhtml$/.test(src) || seen[src] || !text) { return; }
        seen[src] = true;
        if (/Lesson\s+\d+\s+\S.{1,150}?\s\d{1,4}\b/.test(text)) { pages.push({ page: src, text: text.slice(0, 5000) }); }
      });
    };
    var send = function () {
      if (stopped) { return; }
      if (!ready) { setTimeout(send, 500); return; }
      location.hash = start;
      lastTurn = null;
      post({ type: 'lulia-hmh-book', book: { id: BOOK[2], path: BOOK[1].slice(0, 120), title: title, pages: pages } });
      note(pages.length ? 'Sent the contents of ' + title + ' to Lulia.' : 'Lulia found no contents pages in this book.');
    };
    var turn = function () {
      if (stopped) { return; }
      if (n > 60 || (pages.length && misses >= 4)) { send(); return; }
      var before = pages.length;
      lastTurn = '#pagefm' + n + '/';
      location.hash = lastTurn;
      later(function () {
        return Array.prototype.some.call(document.querySelectorAll('iframe'), function (f) {
          return (f.getAttribute('src') || '').indexOf('pagefm' + n + '.xhtml') >= 0 && frameText(f);
        }) ? true : null;
      }, function () { readFrames(); misses = pages.length > before ? 0 : misses + 1; n += 1; turn(); }, 12);
    };
    gathered = true;
    initial = null;
    hello = function () { if (ready && gathered) { post({ type: 'lulia-hmh-hello', version: 4, bookmark: VERSION, via: '__LULIA_VIA__', mode: 'book', reading: null, at: here() }); } };
    note('Lulia is reading the contents pages of ' + title + '... (click here to stop)');
    turn();
    return;
  }
  if (LESSONPAGE.test(location.hash || '')) { readLesson(function (r) { initial = r; gathered = true; hello(); }); }
  else { initial = readModule(); gathered = true; hello(); }
}`;

/** The bookmark's address for the HMH part alone (tests and the walk; teachers drag the one 🟧 Lulia). */
export function hmhBookmarkHref(origin) {
  if (!/^https?:\/\/[a-z0-9.-]+(?::\d+)?$/i.test(String(origin || ''))) throw new Error('Lulia origin');
  const code = ('(' + HMH_READER_SOURCE.replace('__LULIA_ORIGIN__', () => origin).replace(/__LULIA_VIA__/g, 'bookmark') + ')()').replace(/\s+/g, ' ');
  return 'javascript:' + code.replace(/%/g, '%25').replace(/#/g, '%23').replace(/"/g, '%22');
}

const REF = /^[A-Fa-f0-9]{32}$/;
const PROGRAM = /^[A-Za-z0-9_-]{2,40}$/;
const text = (v, n = 160) => (typeof v === 'string' ? v.replace(/\s+/g, ' ').trim().slice(0, n) : '');

/** What arrived from HMH's page, checked here for showing it; the server checks it again before keeping it. */
export function readHmh(raw) {
  if (!raw || raw.kind !== READING || raw.publisher !== 'hmh') return null;
  const id = String(raw.program?.id || '');
  const name = text(raw.program?.name);
  if (!PROGRAM.test(id) || !name) return null;
  const lesson = (x) => (x && REF.test(String(x.ref || '')) && text(x.title)
    ? { ref: String(x.ref).toUpperCase(), unit_label: text(x.unit_label, 40), unit_name: text(x.unit_name), label: text(x.label, 40), title: text(x.title) }
    : null);
  const lessons = (Array.isArray(raw.lessons) ? raw.lessons : []).slice(0, 400).map(lesson).filter(Boolean);
  let detail = null;
  if (raw.lesson) {
    const base = lesson(raw.lesson);
    if (base) {
      detail = { ...base, i_can: text(raw.lesson.i_can, 300), standards_shown: raw.lesson.standards_shown === true,
        standards: (Array.isArray(raw.lesson.standards) ? raw.lesson.standards : []).map((c) => text(c, 41)).filter((c) => /^[A-Za-z0-9][A-Za-z0-9.-]{1,40}$/.test(c)).slice(0, 30),
        // Phase 108: the lesson's pieces, by HMH's own labels (title, component, the group it is listed under).
        pieces: (Array.isArray(raw.lesson.pieces) ? raw.lesson.pieces : []).slice(0, 40)
          .map((p) => ({ title: text(p?.title), component: text(p?.component, 60), group: text(p?.group, 60) }))
          .filter((p) => p.title && p.component) };
    }
  }
  if (!lessons.length && !detail) return null;
  return { kind: 'lulia-hmh-reading', version: 1, publisher: 'hmh', program: { id, name }, group: text(raw.group) || null, lessons, lesson: detail };
}

/** HMH's address for a lesson Lulia has saved. */
export function hmhLessonUrl(programId, ref) {
  return `https://www.hmhco.com/ui/#/allResources/${programId}/pCID/${String(ref).toUpperCase()}`;
}

/** The grade and subject a program is for: "Into Math: Grade 6" is 6 and math; "Into Science: Grades 6-8" is science. */
export function programFit(name) {
  const value = String(name || '');
  const subject = /science/i.test(value) ? 'science' : /math|algebra|geometry/i.test(value) ? 'math' : null;
  const one = value.match(/\bGrade\s*(\d{1,2})\b/i);
  const range = value.match(/\bGrades\s*(\d{1,2})\s*[-–]\s*(\d{1,2})\b/i);
  const grades = one ? [Number(one[1])] : range ? Array.from({ length: Number(range[2]) - Number(range[1]) + 1 }, (_, i) => Number(range[1]) + i) : [];
  return { subject, grades };
}

/** The classes a program is plainly for, by its name's subject and grade (classFit.mjs; the server checks it again). */
export function classesForProgram(name, classes) {
  return (classes || []).filter((c) => !misfit(name, c));
}

/** The class an HMH page (or student book) is saved to: the open class when the program is for it, else the class the
 * teacher chose for this program, else the one class it fits. Never a class of another subject, whatever was chosen. */
export function classForProgram(name, classes, { activeId = null, chosenId = null } = {}) {
  const fits = classesForProgram(name, classes);
  if (fits.some((c) => c.class_id === activeId)) return activeId;
  const chosen = (classes || []).find((c) => c.class_id === chosenId);
  if (chosen && !misfit(name, chosen, { chosen: true })) return chosenId;
  return fits.length === 1 ? fits[0].class_id : null;
}

/** The programs this teacher's HMH listed last time Lulia looked, kept on this computer. */
export const PROGRAMS_KEY = 'lulia.hmh.programs';

/** Why a class has nothing from HMH, when its programs are known: "Your HMH lists no grade 5 Science program." */
export function noProgramNote(cls, names) {
  if (!cls || !(names || []).length || programForClass(cls, names)) return null;
  return `Your HMH lists no grade ${cls.grade_level} ${cls.subject} program. It lists ${names.join(', ')}.`;
}

/** The HMH program a class reads from: one the teacher's HMH lists for its subject and grade (a single grade before
 * a range), else for math the Into Math grade, which HMH offers under "Also available" (the bookmark looks there). */
export function programForClass(cls, names) {
  const kind = ['science', 'math'].find((k) => k === classKind(cls)) || null;
  const grade = classGrades(cls?.grade_level)[0];
  if (!kind || grade === undefined) return null;
  const fits = (names || []).filter((n) => { const f = programFit(n); return f.subject === kind && f.grades.includes(grade); })
    .sort((a, b) => programFit(a).grades.length - programFit(b).grades.length);
  return fits[0] || (kind === 'math' ? `Into Math: Grade ${grade}` : null);
}

/** The tiles a program's Discover page offers to read: its modules, or for Science its disciplines. */
export function tileLabels(tiles, modules) {
  const disciplines = (tiles || []).map((t) => (String(t).match(/^Discipline\s*\d+/i) || [])[0]).filter(Boolean);
  return disciplines.length ? disciplines : (modules || []).map((n) => `Module ${n}`);
}

/** The program the open class reads: the one its HMH lessons came from when that is for the class (or the teacher chose
 * it), else the one its HMH lists for its grade and subject (Phase 114). */
export function programNameFor(cls, names, savedName, { chosen = false } = {}) {
  if (savedName && !misfit(savedName, cls, { chosen })) return savedName;
  return programForClass(cls, names);
}

/** Why what came back from a step is not what Lulia asked HMH for, or null. A page can still show the one before it. */
export function wrongPage(clean, { program, ref, title } = {}) {
  if (!clean) return null;
  if (program && clean.program.name !== program) return `HMH showed ${clean.program.name} when Lulia asked for ${program}`;
  if (!ref) return null;
  const same = (x) => String(x || '').toLowerCase().replace(/[^a-z0-9]+/g, '');
  const got = clean.lesson;
  if (!got || got.ref !== String(ref).toUpperCase()) return 'HMH showed another lesson than the one Lulia asked for';
  if (title && same(got.title) !== same(title)) return `HMH showed “${got.title}” when Lulia asked for “${title}”`;
  return null;
}

/** Every module or discipline a program's Discover page offers, by its label: "Module 6", "Discipline 2". */
export function allTileLabels(tiles) {
  const labels = (tiles || []).map((t) => String(t).replace(/^Last Viewed\s*/i, '').match(/^(Module|Discipline)\s*(\d{1,2})/i))
    .filter(Boolean).map((m) => `${m[1][0].toUpperCase()}${m[1].slice(1).toLowerCase()} ${m[2]}`);
  return [...new Set(labels)];
}

/** What to read for the open class: what its calendar names first, then (when the calendar cannot say, because there is
 * none or its lessons match none of HMH's) every other module or discipline not read yet. */
export function tilesToRead(tiles, need, { read = [], calendarOnly = false } = {}) {
  const asked = (need?.modules || []).length ? tileLabels(tiles, need.modules) : [];
  const says = need && need.window > 0 && !((need.unnamed || 0) + (need.unmatched || 0));
  const rest = calendarOnly || says ? [] : allTileLabels(tiles).filter((label) => !read.includes(label));
  return [...new Set([...asked, ...rest])];
}

/** The units of saved lessons that still have a lesson whose standards were not read, for the teacher to choose from. */
export function unitsToRead(lessons) {
  const units = [];
  for (const lesson of lessons || []) {
    const key = `${lesson.program_name}|${lesson.unit_label}|${lesson.unit_name}`;
    let unit = units.find((u) => u.key === key);
    if (!unit) { unit = { key, name: [lesson.unit_label, lesson.unit_name].filter(Boolean).join(': ') || 'Lessons', lessons: [], total: 0 }; units.push(unit); }
    unit.total += 1;
    if (!lesson.standards_read) unit.lessons.push({ ref: lesson.lesson_ref, program: lesson.program_id, title: lesson.title });
  }
  return units.filter((u) => u.lessons.length);
}

/** The modules or disciplines of a program already read for a class, kept on this computer. */
export const readTilesKey = (classId, program) => `lulia.hmh.read.${classId}.${program}`;

/** The message a Student eBook's contents arrive in (Phase 108). */
export const BOOK_MSG = 'lulia-hmh-book';

/** Each lesson's student book pages from the Student eBook's contents pages, as HMH prints them:
 *  "Module 6 Understand … Module Opener 127 Are You Ready? 128 Lesson 1 Represent Fraction Sums and Differences 129
 *  Lesson 2 … 133 … Module Review 145". A lesson runs to the page before the next one (the last, before the review). */
export function parseBookContents(pages) {
  const order = (p) => Number(String(p?.page || '').match(/pagefm(\d+)/)?.[1] || 0);
  const text = [...(pages || [])].sort((a, b) => order(a) - order(b)).map((p) => String(p?.text || '')).join(' ').replace(/\s+/g, ' ');
  const starts = [...text.matchAll(/Module\s+(\d{1,2})\s+(.+?)\s+Module Opener\s+(\d{1,4})/g)];
  const out = [];
  starts.forEach((m, i) => {
    const chunk = text.slice(m.index + m[0].length, i + 1 < starts.length ? starts[i + 1].index : undefined);
    const review = Number(chunk.match(/Module Review\s+(\d{1,4})/)?.[1]) || null;
    const lessons = [...chunk.matchAll(/Lesson\s+(\d{1,2})\s+(.+?)\s+(\d{1,4})(?=\s+(?:Lesson\s+\d|Module Review|Unit\s+\d|Module\s+\d)|\s*$)/g)]
      .map((l) => ({ number: Number(l[1]), title: l[2].trim(), first: Number(l[3]) }));
    lessons.forEach((l, j) => {
      const next = lessons[j + 1]?.first || review;
      out.push({ unit_number: Number(m[1]), unit_name: m[2].trim().slice(0, 160), lesson_number: l.number, title: l.title.slice(0, 160),
        first_page: l.first, last_page: next && next > l.first ? next - 1 : null });
    });
  });
  return out;
}

export const HMH_USE_LABELS = { print: 'Print', online: 'Online', both: 'Both', lulia: 'Lulia makes its own' };

/** The class the teacher chose for a program whose name does not say (a level, another grade), on this computer. */
export const chosenKey = (programId) => `lulia.hmh.chosen.${programId}`;

/** A lesson's place in the book: "Module 3 · Lesson 2". */
export function lessonPlace(lesson) {
  return [lesson.unit_label, lesson.lesson_label || lesson.label].filter(Boolean).join(' · ');
}
