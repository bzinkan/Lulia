// "🟧 Lulia Fill": a bookmark the teacher keeps in their browser's bookmarks bar (Phase 101). A bookmark that runs code
// always shows Chrome's grey globe (its icon comes from a website, and it opens none), and no page can add a bookmark by
// itself, so the orange square in its name is the brand and the teacher drags it to the bar once.
//
// OptionC's score boxes take no pasted column: a pasted column lands in one box, run together. So Lulia copies the
// scores with each student's name, and the bookmark, clicked on OptionC's Assignment Grades page, puts each score in
// that student's Points box. It never presses Save Grades and never touches a tick box or a comment: the teacher
// checks the boxes and saves. The scores come from the teacher's own clipboard and never leave the page.
//
// A student the page spells another way ("Rivers, Jae'lyn" for Lulia's "Jay'lyn Rivers") is not found, and the
// bookmark never guesses. When a name it could not find shares a word with a name on the page that got no score, it
// offers Check the spelling with Lulia: on that press it hands Lulia's window the names it could not find and the
// names on the page (names only, never a score). Lulia asks the teacher whether they are the same
// student, corrects its own class list to the gradebook's spelling (optioncNames.mjs), and answers with the pairs the
// teacher agreed to; the bookmark then fills those boxes by the same rules as the rest. The deciding stays in Lulia,
// which can change without a new drag.

import { classKind } from './classFit.mjs';

export const FILL_MARK = 'Lulia scores';
// What the bookmark and Lulia's window say to each other about names (the nonce is in the window's address).
export const NAMES_MESSAGE = 'lulia-optionc-names';
export const FILL_MESSAGE = 'lulia-optionc-fill';

/** The bookmark's own test of "the same name": the same words in any order, whatever the accents, apostrophes or
 * capitals, with no Jr or III. It is ``key`` in FILL_SOURCE, and a test holds the two together. */
export const fillKey = (s) => String(s || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[’']/g, '')
  .replace(/[^a-z0-9]+/g, ' ').trim().split(' ').filter((w) => w && !['jr', 'sr', 'ii', 'iii', 'iv'].includes(w)).sort().join(' ');

/** The bookmark's name on the bar: it is the text of the button the teacher drags. Since Phase 104 Fill is one part of
 * the one 🟧 Lulia bookmark (luliaBookmark.mjs), which also reads IXL's Score Grid. */
export const BOOKMARK_NAME = '🟧 Lulia';

/** What Lulia copies for the bookmark: a header line (with the class and its subject, so the bookmark can tell a page of
 * another subject, the newest bookmark's number, so an older one says so, and the class's id, so a name the page spells
 * another way is checked against the right class list), then one "name<TAB>score" line per student with a score. An
 * older bookmark reads the header's first six parts and ignores the rest. */
export function scoresForBookmark(preview, cls, version = '') {
  const head = [FILL_MARK, preview.column.title || '', preview.column.possible ?? '',
    ...(cls ? [cls.name || '', classKind(cls) || '', ...(version ? [version, cls.class_id || ''] : [])] : [])].join('\t');
  const lines = preview.rows.filter((r) => r.value).map((r) => `${r.name}\t${r.value}`);
  return [head, ...lines].join('\n');
}

/** The bookmark's own code. It runs on the gradebook's page, so it imports nothing and keeps to plain DOM. It is kept
 * as text, not as a function of this module, so that no build step can rewrite it (a bundler may add helpers the page
 * does not have). It becomes one line in the bookmark, so it holds no line comments. A page of another assignment asks
 * before any box is filled; only empty Points boxes are filled; Save Grades is never pressed. */
export const FILL_SOURCE = String.raw`function fillFromLulia() {
  const MARK = 'Lulia scores';
  const VERSION = Number('__LULIA_VERSION__') || 0;
  const LULIA = '__LULIA_ORIGIN__';
  const doc = document;
  const key = (s) => String(s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[’']/g, '')
    .replace(/[^a-z0-9]+/g, ' ').trim().split(' ').filter((w) => w && !['jr', 'sr', 'ii', 'iii', 'iv'].includes(w)).sort().join(' ');
  const old = doc.getElementById('lulia-fill');
  if (old) old.remove();
  const panel = doc.createElement('div');
  panel.id = 'lulia-fill';
  panel.style.cssText = 'position:fixed;top:16px;right:16px;z-index:2147483647;width:340px;background:#FFFBF5;border:2px solid #D86C52;'
    + 'border-radius:14px;padding:14px;font:14px/1.4 Arial,sans-serif;color:#2B2118;box-shadow:0 8px 28px rgba(0,0,0,.25)';
  const say = (html) => { panel.querySelector('.lf-body').innerHTML = html; };
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  panel.innerHTML = '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">'
    + '<b style="color:#D86C52">Lulia</b><button type="button" class="lf-close" style="border:0;background:none;font-size:18px;cursor:pointer">×</button></div>'
    + '<div class="lf-body"></div>';
  doc.body.appendChild(panel);
  panel.querySelector('.lf-close').onclick = () => panel.remove();
  const table = doc.querySelector('#tblAssignmentGrades');
  if (!table) {
    say('Open an assignment\'s grades page first (Grading &gt; Assignment Grades), or your IXL Score Grid, then click Lulia again.');
    return;
  }
  say('<p style="margin:0 0 6px">Paste the scores you copied in Lulia:</p>'
    + '<textarea class="lf-text" rows="5" style="width:100%;box-sizing:border-box;font:12px monospace;border:1px solid #ccc;border-radius:8px;padding:6px"></textarea>'
    + '<button type="button" class="lf-go" style="margin-top:8px;background:#D86C52;color:#fff;border:0;border-radius:10px;padding:7px 14px;font-weight:bold;cursor:pointer">Fill the Points boxes</button>');
  const text = panel.querySelector('.lf-text');
  if (navigator.clipboard && navigator.clipboard.readText) {
    navigator.clipboard.readText().then((t) => { if (String(t).startsWith(MARK) && !text.value) text.value = t; }).catch(() => {});
  }
  const fill = (raw, anyway) => {
    const lines = String(raw || '').replace(/\r/g, '').split('\n').filter((l) => l.trim());
    if (!lines.length || !lines[0].startsWith(MARK)) {
      say('That is not what Lulia copies. In Lulia, press <b>Copy for the bookmark</b> on the column, then click the bookmark again.');
      return;
    }
    const [, title, possible, fromClass, subject, newest, cls] = lines[0].split('\t');
    const words = { math: /\b(?:math\w*|algebra|geometry)\b/i, science: /\b(?:sciences?|biology|chemistry|physics)\b/i,
      social: /\b(?:social studies|history|civics|geography)\b/i, ela: /\b(?:english|language arts|ela|reading|literature)\b/i };
    const names = [...doc.querySelectorAll('select option:checked, h1, h2, h3')].map((x) => x.textContent).join(' | ');
    const here = Object.keys(words).filter((k) => words[k].test(names));
    if (!anyway && subject && here.length && !here.includes(subject)) {
      say('<p style="margin:0 0 8px;color:#8A2416"><b>Nothing was filled.</b> These scores are from <b>' + esc(fromClass) + '</b>, and this page looks like <b>'
        + here.map((k) => ({ math: 'math', science: 'science', social: 'social studies', ela: 'language arts' }[k])).join(', ')
        + '</b>. Open the right class here, or copy the right column in Lulia.</p><button type="button" class="lf-any" style="background:#fff;color:#8A2416;border:1px solid #8A2416;'
        + 'border-radius:10px;padding:6px 12px;font-weight:bold;cursor:pointer">It is the right class: fill it</button>');
      panel.querySelector('.lf-any').onclick = () => fill(raw, true);
      return;
    }
    const page = (doc.querySelector('select option:checked') || {}).textContent || '';
    if (!anyway && title && page && !key(page).includes(key(title))) {
      say('<p style="margin:0 0 8px">These scores are for <b>' + esc(title) + '</b> in Lulia, and this page is <b>' + esc(page.trim())
        + '</b>. Is this the right assignment?</p><button type="button" class="lf-any" style="background:#D86C52;color:#fff;border:0;'
        + 'border-radius:10px;padding:7px 14px;font-weight:bold;cursor:pointer">Fill anyway</button>');
      panel.querySelector('.lf-any').onclick = () => fill(raw, true);
      return;
    }
    const rows = [...table.querySelectorAll('tbody tr')].map((tr) => ({ tr, name: (tr.cells[0] && tr.cells[0].innerText) || '', box: tr.querySelector('input.points') }))
      .filter((r) => r.box && r.name.trim() && !/change all/i.test(r.name));
    const byKey = new Map();
    rows.forEach((r) => { const k = key(r.name); byKey.set(k, (byKey.get(k) || []).concat(r)); });
    const put = (box, score) => {
      if (box.value.trim() && box.value.trim() !== score) return false;
      box.value = score;
      ['input', 'change', 'keyup'].forEach((kind) => box.dispatchEvent(new Event(kind, { bubbles: true })));
      box.style.background = '#FFF1C2';
      return true;
    };
    let filled = 0;
    const missing = []; const kept = []; const twice = [];
    const named = new Set(); const scores = new Map();
    lines.slice(1).forEach((line) => {
      const cut = line.lastIndexOf('\t');
      const name = line.slice(0, cut).trim(); const score = line.slice(cut + 1).trim();
      if (!name || !/^\d+(\.\d+)?$/.test(score)) return;
      const hits = byKey.get(key(name)) || [];
      named.add(key(name));
      if (hits.length !== 1) { (hits.length ? twice : missing).push(name); scores.set(key(name), score); return; }
      if (put(hits[0].box, score)) filled += 1; else kept.push(name);
    });
    const open = rows.map((r) => r.name.trim()).filter((n) => !named.has(key(n)));
    const shares = (a, b) => key(a).split(' ').some((w) => key(b).split(' ').includes(w));
    const ask = /^http/.test(LULIA) && missing.some((m) => open.some((o) => shares(m, o)));
    const total = ((doc.body.innerText.match(/Assignment Total Points:\s*([\d.]+)/) || [])[1]) || '';
    const notes = [];
    if (Number(newest) > VERSION) notes.push('This Lulia bookmark is an older one. The newest is in Lulia, under Settings.');
    if (possible && total && Number(total) !== Number(possible)) notes.push('Lulia marked these out of ' + esc(possible) + ' points; this assignment is worth ' + esc(total) + '.');
    if (missing.length) notes.push('Not on this page: ' + missing.map(esc).join(', ') + '.');
    if (ask) notes.push('<span class="lf-more">This page may spell them another way. <button type="button" class="lf-ask" style="background:#fff;color:#8A5A00;border:1px solid #8A5A00;'
      + 'border-radius:10px;padding:4px 10px;font-weight:bold;cursor:pointer">Check the spelling with Lulia</button></span>');
    if (twice.length) notes.push('More than one student here is called ' + twice.map(esc).join(', ') + ': type theirs yourself.');
    if (kept.length) notes.push('Already had a different score, left as it was: ' + kept.map(esc).join(', ') + '.');
    say('<p style="margin:0 0 6px"><b>Filled ' + filled + (filled === 1 ? ' box' : ' boxes') + '</b>' + (fromClass ? ' from ' + esc(fromClass) : '') + ', shaded yellow. Check them, then press <b>Save Grades</b>. Nothing is saved until you do.</p>'
      + notes.map((n) => '<p style="margin:6px 0 0;color:#8A5A00">' + n + '</p>').join(''));
    if (!ask) return;
    panel.querySelector('.lf-ask').onclick = () => {
      const more = panel.querySelector('.lf-more');
      const nonce = crypto.randomUUID();
      const tab = window.open(LULIA + '/grades/optionc#' + nonce, '_blank');
      if (!tab) { more.textContent = 'Allow pop-ups for this site, then click the Lulia bookmark again.'; return; }
      more.textContent = 'Answer in the Lulia tab that opened. This page fills those scores when you do.';
      window.addEventListener('message', (e) => {
        const d = e.data || {};
        if (e.source !== tab || e.origin !== LULIA || d.nonce !== nonce) return;
        if (d.type === 'lulia-optionc-ready') tab.postMessage({ type: 'lulia-optionc-names', nonce, bookmark: VERSION, classId: cls || '', className: fromClass || '', missing, page: rows.map((r) => r.name.trim()) }, LULIA);
        if (d.type !== 'lulia-optionc-fill' || !Array.isArray(d.pairs)) return;
        let added = 0;
        d.pairs.forEach((pair) => {
          if (!Array.isArray(pair)) return;
          const hits = byKey.get(key(pair[1])) || []; const score = scores.get(key(pair[0]));
          if (score && hits.length === 1 && put(hits[0].box, score)) added += 1;
        });
        more.textContent = 'Filled ' + added + ' more' + (added === 1 ? ' box' : ' boxes') + ', shaded yellow, for the names Lulia corrected. Check them, then press Save Grades.';
      });
    };
  };
  panel.querySelector('.lf-go').onclick = () => fill(text.value, false);
}`;

/** The bookmark's address: the code above, run when the bookmark is clicked. The browser decodes the address before
 * it runs it, so only what would change the address (a percent sign, a hash, a quote) is escaped, and runs of
 * spaces are one space: every statement above ends in a semicolon, so the code reads the same on one line. */
export function bookmarkHref() {
  const code = ('(' + FILL_SOURCE + ')()').replace(/\s+/g, ' ');
  return 'javascript:' + code.replace(/%/g, '%25').replace(/#/g, '%23').replace(/"/g, '%22');
}
