// Packaged only for Reader. Keep these two functions self-contained. build.mjs
// embeds them in a static script, without eval or a runtime dependency.
export function reviewedFillPlan(raw, page) {
  const lines = String(raw || '').replace(/\r/g, '').trimEnd().split('\n');
  const [mark, title, possible, fromClass, , , , permission] = lines.shift().split('\t');
  if (permission === 'reader-paused') return { error: 'Reader fill is paused. Use manual entry or a supported export in Lulia.' };
  if (mark !== 'Lulia scores' || !title || !fromClass || !lines.length || lines.length > 300 ||
      permission !== 'reader-fill') return { error: 'Copy these grades again using Copy for Reader in Lulia, or use your existing bookmark.' };
  if (!page.manual) return { error: 'Use the OptionC assignment page with a separate Save Grades button, or enter these scores manually.' };
  const normalize = s => String(s || '').normalize('NFKC').toLowerCase().trim().replace(/\s+/g, ' ');
  const term = /\s+[-–—]\s*(?:trimester|quarter|semester|term)\s+\d+$/;
  const classKey = value => {
    const label = normalize(value).replace(/\bmathematics\b/g, 'math')
      .replace(/\bgrade\s+(?=\d)/g, '').replace(/\b(\d{1,2})(?:st|nd|rd|th)(?:\s+grade)?\b/g, '$1');
    const parts = /^(\d{1,2})\s+([a-z]+(?: [a-z]+)*)$/.exec(label);
    return parts ? parts[2] + ' ' + parts[1] : label;
  };
  const target = page.classes.length === 1 ? normalize(page.classes[0]) : '';
  const source = normalize(fromClass);
  const matchesClass = label => classKey(source) === classKey(term.test(source) ? label : label.replace(term, ''));
  if (!target || !matchesClass(target) || (page.classChoice && !matchesClass(normalize(page.classChoice)))) {
    return { error: !target
      ? 'Reader could not identify one OptionC class. Open Assignment Grades for the class you copied and try again.'
      : 'Lulia has “' + fromClass + '” and OptionC shows “' + page.classes[0] + '”. Check the class and section. Nothing was filled.' };
  }
  const selected = page.assignments.length === 1 ? normalize(page.assignments[0]) : '';
  if (!selected || (normalize(title) !== selected && normalize(title) !== selected.replace(/^\d{1,2}\/\d{1,2}\/\d{4}\s+/, ''))) {
    return { error: 'Select “' + title + '” under Change To in OptionC. Check for duplicate assignment titles before trying again.' };
  }
  if (!(Number(possible) > 0) || Number(possible) !== page.possible) {
    return { error: 'Check the assignment points possible. Nothing was filled.' };
  }
  const key = value => {
    const name = normalize(value).replace(/[’']/g, '');
    const parts = name.split(',');
    return parts.length === 2 ? normalize(parts[1] + ' ' + parts[0]) : name;
  };
  const copied = new Set(), duplicate = new Set();
  const entries = lines.map(line => {
    const [name, score, extra] = line.split('\t');
    const id = key(name);
    if (copied.has(id)) duplicate.add(id);
    copied.add(id);
    return { id, name, score, extra };
  });
  const ready = [], skips = [];
  for (const { id, name, score, extra } of entries) {
    const matches = page.rows.map((row, i) => key(row.name) === id ? i : -1).filter(i => i >= 0);
    const index = matches[0];
    const row = page.rows[index];
    let reason;
    if (!id || extra !== undefined || !/^\d+(?:\.\d+)?$/.test(score) || Number(score) > page.possible) reason = 'Check score';
    else if (duplicate.has(id) || matches.length > 1) reason = 'Duplicate';
    else if (!row) reason = 'No match';
    else if (row.before !== '') reason = 'Existing grade';
    else if (!row.editable) reason = 'Locked or exempt';
    if (reason) skips.push({ name, reason });
    else ready.push({ name, score, index });
  }
  return { fromClass, title, possible, ready, skips };
}

function reviewedFill(plan) {
  const doc = document;
  const table = doc.querySelector('table#tblAssignmentGrades');
  if (!table) return 'unsupported';
  const old = doc.getElementById('lulia-fill');
  if (old) old.remove();
  const panel = doc.createElement('section');
  panel.id = 'lulia-fill';
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-label', 'Fill grades into OptionC');
  panel.style.cssText = 'position:fixed;top:14px;right:14px;z-index:2147483647;width:min(361px,100vw - 28px);max-height:calc(100vh - 28px);overflow:auto;box-sizing:border-box;overflow-wrap:anywhere;padding:16px;background:#fffaf0;color:#153b39;border:1px solid #b5cdbf;border-radius:18px;font:15px/1.45 system-ui,sans-serif;box-shadow:0 6px 28px #153b393d';
  const add = (root, tag, text) => {
    const el = doc.createElement(tag);
    el.textContent = text;
    root.appendChild(el);
    return el;
  };
  const button = (root, css, text, run) => {
    const el = add(root, 'button', text);
    el.type = 'button';
    el.className = css;
    el.style.cssText = 'font:600 14px system-ui;cursor:pointer;padding:9px 14px;margin:6px 0;border:0;border-radius:10px;background:#103e3c;color:#fffaf0';
    el.onclick = event => { if (event.isTrusted && panel.isConnected) run(); };
    return el;
  };
  const close = () => panel.remove();
  const cancel = button(panel, 'lf-close', 'Cancel', close);
  cancel.style.cssText += ';float:right;margin:0;color:#153b39;background:#e4f0e6';
  add(panel, 'strong', 'Fill grades into OptionC');
  const body = add(panel, 'div', '');
  body.setAttribute('aria-live', 'polite');
  const label = add(body, 'label', 'Paste the reviewed scores you copied in Lulia.');
  label.style.cssText = 'display:block;clear:both;padding-top:12px';
  const clipboard = add(label, 'textarea', '');
  clipboard.rows = 5;
  clipboard.spellcheck = false;
  clipboard.autocomplete = 'off';
  clipboard.className = 'lf-text';
  clipboard.style.cssText = 'display:block;width:100%;font:13px monospace;border:1px solid #afcbb7;padding:8px;box-sizing:border-box;margin-top:6px;border-radius:8px';
  const visible = el => el && el.getClientRects().length && el.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}) &&
    !el.closest('[hidden],[aria-hidden="true"],[inert]');
  const shown = selector => Array.from(doc.querySelectorAll(selector)).filter(el => !panel.contains(el) && visible(el));
  const text = el => (el?.innerText || el?.value || '').trim();
  const inspect = () => {
    const selects = shown('select');
    const choices = selects.map(s => [s.selectedOptions[0]?.textContent || '', s.value]);
    const label = s => [s.id, s.name, s.getAttribute('aria-label'),
      ...Array.from(s.labels || []).map(l => Array.from(l.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent).join(' '))].join(' ');
    const onAssignment = /^\/assignment-grades\/?$/i.test(location.pathname);
    const dated = /^\d{1,2}\/\d{1,2}\/\d{4}\s+/;
    const assignmentPick = selects.filter(s => /assignment/i.test(label(s)) ||
      (onAssignment && (/change\s*to/i.test(label(s)) || dated.test(s.selectedOptions[0]?.textContent.trim() || ''))));
    const classPick = selects.filter(s => !assignmentPick.includes(s) && /class|section/i.test(label(s)));
    const unique = (controls, assignment = false) => {
      if (controls.length !== 1 || controls[0].selectedOptions.length !== 1) return [];
      const control = controls[0];
      const canonical = opt => opt.textContent.normalize('NFKC').toLowerCase().replace(/\s+/g,' ').trim();
      const selected = control.selectedOptions[0].textContent.trim();
      const key = opt => assignment ? canonical(opt).replace(dated, '') : canonical(opt);
      return Array.from(control.options).filter(opt => key(opt) === key(control.selectedOptions[0])).length === 1 ? [selected] : [];
    };
    const classHeaders = shown('[data-class-name],h1 + p,h2 + p').filter(el => el.dataset.className ||
      /^assignment grades$/i.test(text(el.previousElementSibling)));
    const pageText = doc.body.innerText;
    const headings = onAssignment ? Array.from(pageText.matchAll(/^\s*assignment\s+grades\s*\(\s*([^()\r\n]{1,160})\s*\)\s*$/gim), m => m[1].trim()) : [];
    const classChoice = unique(classPick)[0];
    const classes = classPick.length && !classChoice ? [] : headings.length ? headings
      : classChoice ? [classChoice] : classHeaders.map(el => el.dataset.className || text(el));
    let assignments = assignmentPick.length ? unique(assignmentPick, true) : shown('[data-assignment-title]').map(el => el.dataset.assignmentTitle);

    /* A custom Change To menu can expose only the rendered choice. Require the
       dated selection and the separate assignment title to agree. */
    if (onAssignment && !assignmentPick.length && !assignments.length) {
      const header = pageText.split(/Assignment Total Points\s*:/i)[0];
      const rendered = Array.from(header.matchAll(/^\s*change\s+to\s*:\s*(\d{1,2}\/\d{1,2}\/\d{4}[ \t]+[^\r\n]+)$/gim), m => m[1].trim());
      if (rendered.length === 1) {
        const title = rendered[0].replace(dated, '');
        const links = shown('a').filter(el => text(el) === title && !table.contains(el));
        if (links.length === 1) assignments = rendered;
      }
    }

    const totals = Array.from(pageText.matchAll(/Assignment Total Points\s*:\s*(\d+(?:\.\d+)?)(?![\d.,])/gi));
    const possible = totals.length === 1 ? Number(totals[0][1]) : 0;
    const manual = visible(table) && doc.querySelectorAll('#tblAssignmentGrades').length === 1 &&
      doc.querySelector('#tblAssignmentGrades') === table &&
      !doc.querySelector('input[type=password],[data-autosave]:not([data-autosave="false"]),[data-auto-save]:not([data-auto-save="false"])') &&
      !/\bauto[- ]?sav(?:e|ing|ed|es)\b|\bsave[ds]? automatically\b/i.test(doc.body.innerText) &&
      shown('button,input[type=submit],input[type=button],a').some(el => !el.disabled && /^save grades$/i.test(text(el)));
    const rows = Array.from(table.querySelectorAll('tbody tr')).map(tr => {
      const boxes = tr.querySelectorAll('input.points');
      const box = boxes[0];
      const name = tr.cells[0]?.innerText?.trim() || '';
      const status = [tr, box?.closest('td'), box].filter(Boolean).flatMap(el =>
        [el.dataset.status, el.title, el.getAttribute('aria-label')]).concat(tr.innerText).join(' ');
      const editable = boxes.length === 1 && visible(box) && !box.matches(':disabled,[readonly],[aria-readonly=true],[aria-disabled=true],[onchange],[oninput],[onblur]') &&
        ['text','number'].includes(box.type) && !tr.querySelector('input[type=checkbox]:checked,input[type=radio]:checked') &&
        !/\b(?:excused|exempt|excluded|missing|locked|ex)\b/i.test(status) && !/change all/i.test(name);
      return { box, name, before: box?.value, editable };
    });
    return { classes, classChoice, assignments, possible, manual, rows,
      stamp: JSON.stringify([location.href, choices, classes, assignments, possible, rows.map(r => r.name)]) };
  };
  const preview = () => {
    const raw = clipboard.value;
    const page = inspect();
    const expires = Date.now() + 5 * 60_000;
    const review = plan(raw, page);
    body.replaceChildren();
    if (review.error) { add(body, 'p', review.error); return; }
    add(body, 'p', review.fromClass + ' → ' + page.classes[0]);
    add(body, 'p', page.assignments[0] + ' · ' + review.possible + ' points');
    add(body, 'strong', review.ready.length + ' to fill · ' + review.skips.length + ' skipped');
    const list = add(body, 'ul', '');
    list.style.cssText = 'padding-left:18px;max-height:40vh;overflow:auto';
    for (const row of review.ready) add(list, 'li', row.name + ' · ' + row.score + ' / ' + review.possible);
    for (const row of review.skips) add(list, 'li', row.name + ' · ' + row.reason);
    if (!review.ready.length) return;
    add(body, 'p', 'Check the class, assignment and scores. You will save the grades yourself.');
    const confirm = button(body, 'lf-confirm', 'Fill empty points boxes', () => {
      confirm.disabled = true;
      const current = inspect();
      let count = 0;
      if (Date.now() >= expires || page.stamp !== current.stamp || !current.manual) {
        body.textContent = 'The assignment changed or the review expired. Nothing was filled. Open Reader again.';
        return;
      }
      const fresh = plan(raw, current);
      for (const { index, score } of review.ready) {
        const box = page.rows[index].box;
        if (!fresh.ready?.some(row => row.index === index && row.score === score) ||
            current.rows[index].box !== box || !table.contains(box) || box.value !== '' || !visible(box)) continue;
        box.value = score;
        if (box.value !== score) continue;
        box.style.background = '#fff0cb';
        count++;
      }
      body.textContent = 'Filled ' + count + ' boxes. Skipped ' + (review.ready.length + review.skips.length - count) +
        '. Check the highlighted scores and press Save Grades in OptionC yourself.';
      cancel.textContent = 'Close';
    });
    confirm.focus();
  };
  button(body, 'lf-go', 'Preview grades', preview);
  panel.onkeydown = e => { if (e.key === 'Escape') close(); };
  doc.body.appendChild(panel);
  clipboard.focus();
}

export const READER_FILL_SOURCE = 'function readerFill(){return (' + reviewedFill.toString() +
  ')(' + reviewedFillPlan.toString() + ');}';
