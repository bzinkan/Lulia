// HMH Ed contents through the one 🟧 Lulia bookmark (Phase 106). Brian teaches 6th grade from HMH Into Math and
// Into Science, which he reaches through Clever. Clicked on HMH, the bookmark reads only what HMH shows him:
//  - a program's Discover page: the program, the module (or Science's units) and each lesson's number, title and
//    HMH link;
//  - a lesson's page: the lesson's I Can objective and the standards HMH aligns it to, which HMH shows behind its
//    own Information and Show Standards buttons (the bookmark presses Show Standards, which only shows them).
// It reads nothing else: no lesson text, no student book, no classes, no Reports, and no request to HMH. The reading
// goes only to the Lulia window it opens (Add from HMH, /curriculum/hmh), as the IXL part does.

export const HMH_ORIGIN = /^https:\/\/(?:www\.)?hmhco\.com$/;
export const HMH_DISCOVER_URL = 'https://www.hmhco.com/ui/#/discover';
export const HMH_ICON = 'https://www.hmhco.com/favicon.ico';
export const READY = 'lulia-hmh-ready';
export const READING = 'lulia-hmh-reading';
export const LESSON_PATH = /^https:\/\/www\.hmhco\.com\/ui\/#\/allResources\/[A-Za-z0-9_-]+\/pCID\/[A-F0-9]{32}$/;

// Runs on HMH's page when the bookmark is clicked. Every statement ends in a semicolon and there are no line
// comments, because the bookmark's address is this code on one line. The Lulia window is opened at once (a window
// opened later is stopped as a pop-up); a lesson's standards arrive a moment after Show Standards is pressed, and the
// reading goes once the page has them and Lulia has said it is ready.
export const HMH_READER_SOURCE = String.raw`function luliaHmh() {
  var LULIA = '__LULIA_ORIGIN__';
  var say = function (m) { window.alert('Lulia: ' + m); };
  var hash = location.hash || '';
  var prog = hash.match(/^#\/discover\/([A-Za-z0-9_-]+)\/?$/);
  var les = hash.match(/^#\/allResources\/([A-Za-z0-9_-]+)\/pCID\/([A-Fa-f0-9]{32})\/?$/);
  if (!/(^|\.)hmhco\.com$/.test(location.hostname) || location.pathname.indexOf('/ui') !== 0 || (!prog && !les)) {
    say('Open your program in HMH Discover (Into Math or Into Science), or one of its lessons, then click Lulia again.');
    return;
  }
  var clean = function (t) { return String(t || '').replace(/\s+/g, ' ').trim(); };
  var leaves = function (el) {
    return Array.prototype.filter.call(el.querySelectorAll('*'), function (x) { return x.children.length === 0 && clean(x.textContent); })
      .map(function (x) { return { el: x, text: clean(x.textContent) }; });
  };
  var UNIT = /^(Module|Unit|Chapter|Topic)\s*(\d+)\s*:?\s*(.*)$/i;
  var LESSON = /^Lesson\s*(\d+)\s*:?\s*(.*)$/i;
  var reading = { kind: 'lulia-hmh-reading', version: 1, publisher: 'hmh', program: { id: (prog || les)[1], name: '' },
    group: null, lessons: [], lesson: null };
  var what = '';
  var panel = null;
  if (prog) {
    var main = document.querySelector('main') || document.body;
    reading.program.name = clean((main.querySelector('h1') || {}).textContent);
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
      if (!ref) { continue; }
      reading.lessons.push({ unit_label: unit.label, unit_name: unit.name, label: 'Lesson ' + l[1], title: clean(l[2]), ref: ref[1] });
    }
    if (!reading.lessons.length) {
      say('Lulia found no lessons on this page. Choose a module (or a Science discipline) in Discover, wait for its lessons to show, then click again.');
      return;
    }
    what = reading.lessons.length + ' lessons of ' + (reading.lessons[0].unit_label || reading.program.name);
  } else {
    panel = Array.prototype.filter.call(document.querySelectorAll('aside, [role="complementary"]'), function (x) { return /Lesson information/i.test(x.textContent); })[0];
    if (!panel) { say('Wait for the lesson to finish loading, then click Lulia again.'); return; }
    var bits = leaves(panel);
    var path = (bits.filter(function (x) { return x.text.indexOf(' / ') > 0; })[0] || {}).text || '';
    var steps = path.split(' / ');
    reading.program.name = clean(steps[0]);
    var unitStep = steps.filter(function (s) { return UNIT.test(clean(s)); }).slice(-1)[0] || '';
    var um = clean(unitStep).match(UNIT);
    reading.group = clean(steps.filter(function (s) { return /^Discipline\s*\d+/i.test(clean(s)); })[0] || '') || null;
    var heading = clean((panel.querySelector('h2') || {}).textContent);
    var lm = heading.match(LESSON);
    if (!lm) { say('Lulia could not find this lesson\'s number and title. Open the lesson from Discover, then click again.'); return; }
    var after = function (label) {
      for (var j = 0; j < bits.length - 1; j++) {
        if (new RegExp('^' + label + '$', 'i').test(bits[j].text)) {
          for (var k = j + 1; k < bits.length; k++) { if (bits[k].el.tagName === 'LI') { return bits[k].text; } if (bits[k].el.tagName === 'B') { return ''; } }
        }
      }
      return '';
    };
    reading.lesson = { ref: les[2], unit_label: um ? um[1] + ' ' + um[2] : '', unit_name: um ? clean(um[3]) : '',
      label: 'Lesson ' + lm[1], title: clean(lm[2]), i_can: after('I Can Objective'), standards: [], standards_shown: false };
    what = (um ? um[1] + ' ' + um[2] + ', ' : '') + 'Lesson ' + lm[1];
  }
  var codesNow = function () {
    if (!panel) { return []; }
    var all = leaves(panel);
    var start = -1;
    for (var j = 0; j < all.length; j++) { if (/Learning Standards/i.test(all[j].text)) { start = j; } }
    if (start < 0) { return []; }
    return all.slice(start + 1).map(function (x) { return x.text; })
      .filter(function (t) { return /^[A-Za-z0-9]+(\.[A-Za-z0-9-]+){2,}$/.test(t); });
  };
  var note = function (m) {
    var old = document.getElementById('lulia-hmh-note');
    if (old) { old.remove(); }
    var d = document.createElement('div');
    d.id = 'lulia-hmh-note';
    d.setAttribute('role', 'status');
    d.style.cssText = 'position:fixed;right:16px;bottom:16px;z-index:2147483647;max-width:340px;background:#fff;border:2px solid #D86C52;border-radius:12px;padding:12px 14px;font:14px/1.4 sans-serif;color:#3b2f27;box-shadow:0 6px 24px rgba(0,0,0,.18);cursor:pointer';
    d.textContent = m;
    d.onclick = function () { d.remove(); };
    document.body.appendChild(d);
    setTimeout(function () { if (d.parentNode) { d.remove(); } }, 15000);
  };
  var w = window.open(LULIA + '/curriculum/hmh', 'lulia-hmh');
  if (!w) { say('Your browser stopped Lulia opening. Allow pop-ups for hmhco.com, then click again.'); return; }
  note('Sending ' + what + ' to Lulia...');
  var ready = false;
  var gathered = !panel;
  var sent = false;
  var send = function () {
    if (sent || !ready || !gathered) { return; }
    sent = true;
    window.removeEventListener('message', hear);
    w.postMessage({ type: 'lulia-hmh-reading', reading: reading }, LULIA);
    note('Sent ' + what + ' to Lulia.' + (panel ? '' : ' For a lesson\'s standards and I Can, open the lesson here and click Lulia again.'));
  };
  var hear = function (e) {
    if (e.origin !== LULIA || e.source !== w || !e.data || e.data.type !== 'lulia-hmh-ready') { return; }
    ready = true;
    send();
  };
  window.addEventListener('message', hear);
  setTimeout(function () { window.removeEventListener('message', hear); }, 180000);
  if (panel) {
    var found = codesNow();
    if (!found.length) {
      var show = Array.prototype.filter.call(panel.querySelectorAll('button'), function (b) { return /show standards/i.test(b.getAttribute('aria-label') || b.textContent); })[0];
      if (show) { show.click(); }
    }
    var tries = 0;
    var wait = function () {
      var codes = codesNow();
      if (codes.length || tries >= 24) {
        reading.lesson.standards = codes;
        reading.lesson.standards_shown = codes.length > 0;
        gathered = true;
        send();
        return;
      }
      tries += 1;
      setTimeout(wait, 250);
    };
    wait();
  }
}`;

/** The bookmark's address for the HMH part alone (tests and the walk; teachers drag the one 🟧 Lulia). */
export function hmhBookmarkHref(origin) {
  if (!/^https?:\/\/[a-z0-9.-]+(?::\d+)?$/i.test(String(origin || ''))) throw new Error('Lulia origin');
  const code = ('(' + HMH_READER_SOURCE.replace('__LULIA_ORIGIN__', () => origin) + ')()').replace(/\s+/g, ' ');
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
        standards: (Array.isArray(raw.lesson.standards) ? raw.lesson.standards : []).map((c) => text(c, 41)).filter((c) => /^[A-Za-z0-9][A-Za-z0-9.-]{1,40}$/.test(c)).slice(0, 30) };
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

/** The classes a program fits, best first: the subject and a grade it covers. */
export function classesForProgram(name, classes) {
  const fit = programFit(name);
  const kind = (subject) => (/science/i.test(subject || '') ? 'science' : /math/i.test(subject || '') ? 'math' : null);
  const grade = (value) => Number(String(value || '').match(/\d{1,2}/)?.[0]);
  return (classes || []).filter((c) => kind(c.subject) === fit.subject && (!fit.grades.length || fit.grades.includes(grade(c.grade_level))));
}

/** The class a program was last saved to on this computer. */
export const classMemoryKey = (programId) => `lulia.hmh.class.${programId}`;

/** A lesson's place in the book: "Module 3 · Lesson 2". */
export function lessonPlace(lesson) {
  return [lesson.unit_label, lesson.lesson_label || lesson.label].filter(Boolean).join(' · ');
}
