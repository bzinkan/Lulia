// Packaged only for Reader. Keep packaged functions self-contained. build.mjs
// embeds them in a static script, without eval or a runtime dependency.
export function compareFillTarget(raw, page) {
  const lines = String(raw || '').replace(/\r/g, '').trimEnd().split('\n');
  const header = lines.shift().split('\t');
  const [mark, title, possible, fromClass, , , classId, permission] = header;
  if (permission === 'reader-paused') return { blocked: 'Reader fill is paused. Use manual entry or a supported export in Lulia.' };
  if (header.length !== 8 || mark !== 'Lulia scores' || !title?.trim() || !fromClass?.trim() || !lines.length || lines.length > 300 ||
      permission !== 'reader-fill') return { blocked: 'Copy these grades again using Copy for Reader in Lulia, or use your existing bookmark.' };
  if (!page.manual) return { blocked: 'Use the OptionC assignment page with a separate Save Grades button, or enter these scores manually.' };
  const normalize = s => String(s || '').normalize('NFKC').toLowerCase().trim().replace(/\s+/g, ' ');
  const term = /\s+[-–—]\s*(?:trimester|quarter|semester|term)\s+\d+$/;
  const classKey = value => {
    const label = normalize(value).replace(/\bmathematics\b/g, 'math')
      .replace(/\bgrade\s+(?=\d)/g, '').replace(/\b(\d{1,2})(?:st|nd|rd|th)(?:\s+grade)?\b/g, '$1');
    const parts = /^(\d{1,2})\s+([a-z]+(?: [a-z]+)*)$/.exec(label);
    return parts ? parts[2] + ' ' + parts[1] : label;
  };
  const readable = value => value && !/(?:\.\.\.|…)$/.test(value) &&
    !/^(?:-+\s*)?(?:(?:please )?(?:select|choose)(?: (?:a|an|the))? )?(?:class|section|assignment)(?:\s*-+)?$|^(?:select|choose|change to|all classes)$/i.test(value);
  const label = page.classes.length === 1 ? normalize(page.classes[0]) : '';
  const classEvidence = [page.classChoice, ...(page.classHeaders || [])].filter(Boolean).map(normalize);
  const sameClass = (a,b) => classKey(a) === classKey(b) ||
    (!term.test(a) && classKey(a) === classKey(b.replace(term, '')));
  if (!readable(label) || classEvidence.some(other => !sameClass(other,label) && !sameClass(label,other))) {
    return { blocked: 'Open Assignment Grades from one class in OptionC and try again. If the class is still unclear, enter grades manually.' };
  }
  const selected = page.assignments.length === 1 ? normalize(page.assignments[0]) : '';
  const undated = selected.replace(/^\d{1,2}\/\d{1,2}\/\d{4}\s+/, '');
  if (!readable(undated)) return { blocked: 'Choose one assignment in OptionC. Check for duplicate titles and try again.' };
  if (!/^\d+(?:\.\d+)?$/.test(possible) || !Number.isFinite(page.possible) || page.possible <= 0 || Number(possible) !== page.possible) {
    return { blocked: 'Check the assignment points possible. Nothing was filled.' };
  }
  const source = { classId, fromClass, title, possible };
  const target = { label: page.classes[0], assignment: page.assignments[0] };
  return { blocked: null, source, target, lines,
    classState: sameClass(normalize(fromClass),label) ? 'exact' : 'needsConfirmation',
    assignmentState: [selected,undated].includes(normalize(title)) ? 'exact' : 'needsConfirmation' };
}

export function reviewedFillPlan(raw, page, decisions = {}) {
  const comparison = compareFillTarget(raw,page);
  if (comparison.blocked) return { error: comparison.blocked };
  const { lines, source: { fromClass, title, possible } } = comparison;
  const normalize = s => String(s || '').normalize('NFKC').toLowerCase().trim().replace(/\s+/g, ' ');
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
  let matched = 0;
  const ready = [], replacements = [], unchanged = [], skips = [];
  const valid = value => /^\d+(?:\.\d+)?$/.test(value) && Number(value) <= page.possible;
  for (const { id, name, score, extra } of entries) {
    const matches = page.rows.map((row, i) => key(row.name) === id ? i : -1).filter(i => i >= 0);
    const index = matches[0];
    const row = page.rows[index];
    if (id && row && !duplicate.has(id) && matches.length === 1) matched++;
    let reason;
    if (!id || extra !== undefined || !valid(score)) reason = 'Check score';
    else if (duplicate.has(id) || matches.length > 1) reason = 'Duplicate';
    else if (!row) reason = 'No match';
    else if (!row.editable) reason = row.reason || 'Locked or exempt';
    else if (row.before !== '' && !valid(row.before)) reason = 'Check existing grade';
    if (reason) {
      skips.push({ name, reason });
      continue;
    }
    const group = row.before === '' ? ready : Number(row.before) === Number(score) ? unchanged : replacements;
    group.push({ name, score, before:row.before, index });
  }
  if (!matched) return { error: 'No students matched uniquely. Check the class and student names before trying again.' };
  const pending = (comparison.classState !== 'exact' || decisions.askClass) && !decisions.classConfirmed ? 'class'
    : comparison.assignmentState !== 'exact' && !decisions.assignmentConfirmed ? 'assignment' : null;
  if (pending) return { error: 'Check the ' + pending + ' in OptionC.', pending, matched, fromClass, title, possible };
  return { fromClass, title, possible, matched, ready, replacements, unchanged, skips };
}

export function validateSelected(snapshot, current, selected, now) {
  const stop = { writes: [], error: 'The page changed or the review expired. Preview grades again.' };
  const {raw, page, decisions, expires, review} = snapshot;
  if (now >= expires || !current.manual || !selected.size || page.stamp !== current.stamp) return stop;
  const latest = reviewedFillPlan(raw, current, decisions);
  if (latest.error) return stop;
  const writes = [];
  for (const choice of selected) {
    const {index, name, before, score} = choice;
    const group = before === '' ? 'ready' : 'replacements';
    if (!review[group].includes(choice) || !latest[group].some(row =>
      row.index === index && row.name === name && row.before === before && row.score === score)) return stop;
    const box = current.rows[index]?.box;
    if (!box?.isConnected || box !== page.rows[index].box || box.value !== before) return stop;
    writes.push({box, name, before, score});
  }
  return {writes,error:null};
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
  panel.style.cssText = 'position:fixed;top:14px;right:14px;z-index:2147483647;width:min(430px,100vw - 28px);max-height:calc(100vh - 28px);overflow:auto;box-sizing:border-box;overflow-wrap:anywhere;padding:16px;background:#fffaf0;color:#153b39;border:1px solid #b5cdbf;border-radius:18px;font:15px/1.45 system-ui,sans-serif;box-shadow:0 6px 28px #153b393d';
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
    el.style.cssText = 'font:600 14px system-ui;cursor:pointer;padding:9px 14px;margin:6px 6px 6px 0;border:0;border-radius:10px;background:#103e3c;color:#fffaf0';
    el.onclick = event => { if (event.isTrusted && panel.isConnected && el.isConnected && !el.disabled) run(); };
    return el;
  };
  let expiry;
  const preference = async (op, pair) => {
    try {
      const result = await chrome.runtime.sendMessage({type:'optionc-class',op,pair});
      return result || 'unavailable';
    } catch { return 'unavailable'; }
  };
  const close = () => {
    clearTimeout(expiry);
    panel.remove();
    preference('close');
  };
  const cancel = button(panel, 'lf-close', 'Cancel', close);
  cancel.style.cssText += ';float:right;margin:0;color:#153b39;background:#e4f0e6';
  add(panel, 'strong', 'Fill grades into OptionC').style.cssText = 'display:block;font-size:18px;padding:6px 0 12px';
  const body = add(panel, 'div', '');
  body.setAttribute('aria-live', 'polite');
  const reset = () => {
    clearTimeout(expiry);
    body.replaceChildren();
    body.className = '';
    panel.scrollTop = 0;
  };
  const secondary = (root, css, title, action) => {
    const el = button(root, css, title, action);
    el.style.cssText += ';background:#e4f0e6;color:#153b39';
    return el;
  };
  const paste = (message = '') => {
    reset();
    if (message) add(body, 'p', message);
    const label = add(body, 'label', 'Paste the reviewed scores you copied in Lulia.');
    label.style.cssText = 'display:block;clear:both;padding-top:12px';
    const clipboard = add(label, 'textarea', '');
    clipboard.id = label.htmlFor = 'lf-scores';
    clipboard.placeholder = 'Click here and press ' + (/Mac/i.test(navigator.platform) ? '⌘V' : 'Ctrl+V') + ' to paste your Lulia scores';
    clipboard.rows = 4;
    clipboard.spellcheck = false;
    clipboard.autocomplete = 'off';
    clipboard.className = 'lf-text';
    clipboard.style.cssText = 'display:block;width:100%;font:13px monospace;border:1px solid #afcbb7;padding:8px;box-sizing:border-box;margin-top:6px;border-radius:8px';
    const go = button(body, 'lf-go', 'Preview grades', () => preview(clipboard.value));
    clipboard.oninput = () => {
      go.disabled = !clipboard.value.trim();
      go.style.opacity = go.disabled ? '0.55' : '1';
    };
    clipboard.oninput();
    const clear = secondary(body,'lf-clear','Forget all class matches on this browser',() => {
      if (!clear.dataset.confirm) {
        clear.dataset.confirm = 'yes';
        clear.textContent = 'Confirm forgetting all class matches';
        return;
      }
      clear.disabled = true;
      preference('clear').then(result => {
        clear.textContent = result === 'none' ? 'Class matches removed' : 'Could not clear matches. Reopen Reader and try again.';
      });
    });
    clear.style.cssText += ';font-size:12px;background:transparent;text-decoration:underline';
    clipboard.focus();
  };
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
    const pageText = doc.body.innerText.replace(panel.innerText, '');
    const headings = onAssignment ? Array.from(pageText.matchAll(/^\s*assignment\s+grades\s*\(\s*([^()\r\n]{1,160})\s*\)\s*$/gim), m => m[1].trim()) : [];
    const classChoice = unique(classPick)[0];
    const headerLabels = classHeaders.map(el => el.dataset.className || text(el));
    const classes = classPick.length && !classChoice ? [] : headings.length ? headings
      : headerLabels.length ? headerLabels : classChoice ? [classChoice] : [];
    let assignments = assignmentPick.length ? unique(assignmentPick, true) : shown('[data-assignment-title]').map(el => el.dataset.assignmentTitle);

    /* A custom Change To menu can expose only the rendered choice. Require the
       dated selection and the separate assignment title to agree. */
    const assignmentLinks = shown('a').filter(el => !table.contains(el));
    let titleLinks = assignmentLinks.filter(el => el.matches('[href*="/assignment/"],[data-assignment-title]'));
    if (onAssignment && !assignmentPick.length) {
      const header = pageText.split(/Assignment Total Points\s*:/i)[0];
      const rendered = Array.from(header.matchAll(/^\s*change\s+to\s*:\s*(\d{1,2}\/\d{1,2}\/\d{4}[ \t]+[^\r\n]+)$/gim), m => m[1].trim());
      if (rendered.length === 1) {
        const title = rendered[0].replace(dated, '');
        const links = assignmentLinks.filter(el => text(el) === title);
        assignments = links.length === 1 ? rendered : [];
        titleLinks = Array.from(new Set([...links,...titleLinks]));
      } else if (rendered.length || /change\s+to\s*:/i.test(header)) assignments = [];
    }

    const titles = shown('[data-assignment-title]').map(el => el.dataset.assignmentTitle.trim())
      .concat(titleLinks.map(text));
    if (titleLinks.length > 1 || titles.some(title => title.replace(dated,'') !== assignments[0]?.replace(dated,''))) assignments = [];
    const assignmentIds = [titleLinks.map(link => link.href),
      shown('[data-assignment-id]').map(el => el.dataset.assignmentId),
      assignmentPick.map(el => el.selectedOptions[0]?.dataset.assignmentId)];
    const totals = Array.from(pageText.matchAll(/Assignment Total Points\s*:\s*(\d+(?:\.\d+)?)(?![\d.,])/gi));
    const possible = totals.length === 1 ? Number(totals[0][1]) : 0;
    const manual = visible(table) && doc.querySelectorAll('#tblAssignmentGrades').length === 1 &&
      doc.querySelector('#tblAssignmentGrades') === table &&
      !doc.querySelector('input[type=password],[data-autosave]:not([data-autosave="false"]),[data-auto-save]:not([data-auto-save="false"])') &&
      !/\bauto[- ]?sav(?:e|ing|ed|es)\b|\bsave[ds]? automatically\b/i.test(pageText) &&
      shown('button,input[type=submit],input[type=button],a').some(el => !el.matches(':disabled,[aria-disabled=true]') && /^save grades$/i.test(text(el)));
    const rows = Array.from(table.querySelectorAll('tbody tr')).map(tr => {
      const boxes = tr.querySelectorAll('input.points');
      const box = boxes[0];
      const name = tr.cells[0]?.innerText?.trim() || '';
      const status = [tr, box?.closest('td'), box].filter(Boolean).flatMap(el =>
        [el.dataset.status, el.title, el.getAttribute('aria-label')]).concat(tr.innerText).join(' ');
      const checked = tr.querySelector('input[type=checkbox]:checked,input[type=radio]:checked');
      const editable = boxes.length === 1 && !box.validity.badInput && visible(box) && !box.matches(':disabled,[readonly],[aria-readonly=true],[aria-disabled=true],[onchange],[oninput],[onblur]') &&
        ['text','number'].includes(box.type) && !checked &&
        !/\b(?:excused|exempt|excluded|missing|late|hidden|locked|ex)\b/i.test(status) && !/change all/i.test(name);
      const flag = checked && table.querySelector('thead tr:last-child')?.cells[checked.closest('td')?.cellIndex]?.innerText.trim();
      const reason = box?.validity.badInput ? 'Unfinished number' : ({E:'Excused',L:'Late',M:'Missing',H:'Hidden'})[flag];
      return { box, name, before: box?.value, editable, reason };
    });
    const one = selector => {
      const nodes = shown(selector);
      return nodes.length === 1 ? nodes[0] : null;
    };
    const school = one('[data-school-name]')?.dataset.schoolName ||
      text(one('.school-name, #schoolName, #school-name, .schoolName, .navbar-brand .school-title, [aria-label="School"]'));
    const term = one('[data-term-name]')?.dataset.termName ||
      classes[0]?.match(/[-–—]\s*((?:trimester|quarter|semester|term)\s+\d+)$/i)?.[1] || '';
    const section = one('[data-section-id]')?.dataset.sectionId ||
      classPick[0]?.selectedOptions[0]?.getAttribute('value') || '';
    const scope = { school, term, section, account: one('[data-account-id]')?.dataset.accountId || '',
      year: one('[data-school-year]')?.dataset.schoolYear || '', end: one('[data-term-end]')?.dataset.termEnd || '' };
    return { classes, classChoice, classHeaders:headerLabels, assignments, possible, manual, rows, scope,
      stamp: JSON.stringify([location.href, choices, classes, headerLabels, assignments, assignmentIds, possible, scope, rows.map(r => r.name)]) };
  };
  const preview = async raw => {
    reset();
    const page = inspect();
    const expires = Date.now() + 5 * 60_000;
    const comparison = compareFillTarget(raw,page);
    const pairData = comparison.blocked ? null :
      {...page.scope,classId:comparison.source.classId,label:comparison.target.label};
    const pending = add(body,'div','Checking the class…');
    let saved = pairData ? await preference('lookup',pairData) : 'unavailable';
    if (!pending.isConnected) return;
    const decisions = {classConfirmed:saved === 'matched', askClass:['different','suggestion'].includes(saved)};
    const stale = () => paste('The page changed or the review expired. Paste again and preview grades.');
    expiry = setTimeout(stale, expires - Date.now());
    const render = () => {
      if (Date.now() >= expires || !panel.isConnected) return stale();
      body.replaceChildren();
      body.className = 'lf-result';
      panel.scrollTop = 0;
      const review = plan(raw, page, decisions);
      const back = () => secondary(body, 'lf-back', 'Back to paste', () => paste());
      if (review.error && !review.pending) {
        add(body, 'p', review.error);
        back().focus();
        return;
      }
      const check = review.pending;
      const heading = add(body, 'strong', check === 'class' ? 'Are these the same class?' :
        check === 'assignment' ? 'Is this the same assignment?' : 'Review grades');
      heading.style.cssText = 'display:block;font-size:17px;margin:6px 0';
      heading.tabIndex = -1;
      heading.focus();
      const pair = (name, from, to) => {
        const card = add(body, 'div', '');
        card.style.cssText = 'padding:10px 12px;border-radius:10px;background:#f3eadb;margin:6px 0';
        add(card, 'strong', name);
        add(card, 'div', 'Lulia · ' + from);
        add(card, 'div', 'OptionC · ' + to);
        return card;
      };
      const classCard = pair('Class', review.fromClass, page.classes[0]);
      const details = [page.scope.school, page.scope.year,
        page.classes[0].includes(page.scope.term) ? '' : page.scope.term].filter(Boolean);
      if (details.length) add(classCard,'div',details.join(' · '));
      const forget = async op => {
        const current = heading;
        const result = await preference(op,pairData);
        if (!current.isConnected) return;
        if (result !== 'none') {
          add(classCard,'p','Could not forget the match. Open Reader again and retry.');
          return;
        }
        saved = result;
        decisions.classConfirmed = decisions.assignmentConfirmed = false;
        decisions.askClass = true;
        render();
      };
      if (saved === 'matched' || saved === 'suggestion' || saved === 'different') {
        add(classCard,'strong', saved === 'different' ? 'A different class was saved. Check the section.' :
          saved === 'matched' ? 'Remembered class' : 'Remembered suggestion · confirm the class each time');
        const tools = add(classCard,'div','');
        if (check !== 'class') secondary(tools,'lf-change','Change',() => {
          decisions.askClass = true;
          decisions.classConfirmed = decisions.assignmentConfirmed = false;
          render();
        });
        secondary(tools,'lf-forget','Forget',() => forget('forget'));
      }
      if (check !== 'class') pair('Assignment · ' + review.possible + ' points', review.title, page.assignments[0]);
      if (check) {
        add(body, 'p', review.matched + (review.matched === 1 ? ' student matched.' : ' students matched.') +
          (check === 'class' ? ' Check the section and term.' : ' Check the title, date and points.'));
        const isClass = check === 'class';
        let remember;
        if (isClass && saved === 'unavailable') {
          add(body,'p','Use this class once. Reader needs school and term details and browser storage to remember it.');
        } else if (isClass && ['none','different'].includes(saved)) {
          const opt = add(body,'label','');
          opt.style.cssText = 'display:block;padding:8px 0;cursor:pointer';
          remember = add(opt,'input','');
          remember.type = 'checkbox';
          remember.className = 'lf-remember';
          opt.append(' Remember this class on this browser');
          if (!page.scope.section || !page.scope.account || !page.scope.year) {
            add(body,'small','Reader can suggest this class but will ask you to confirm it each time.').style.display = 'block';
          }
        }
        const accept = button(body, isClass ? 'lf-class' : 'lf-assignment',
          isClass ? (saved === 'suggestion' ? 'Confirm class' : 'Use this class') : 'Use this assignment once', async () => {
          if (Date.now() >= expires || page.stamp !== inspect().stamp) return stale();
          if (remember?.checked) {
            accept.disabled = true;
            const result = await preference('remember',pairData);
            if (!accept.isConnected) return;
            saved = result;
            if (saved === 'unavailable') {
              render();
              return;
            }
          }
          if (isClass) decisions.classConfirmed = true;
          else decisions.assignmentConfirmed = true;
          render();
        });
        secondary(body, 'lf-choose', isClass ? 'Choose another class in OptionC' : 'Choose another assignment', close);
        back();
        return;
      }
      const selected = new Set(review.ready);
      const list = add(body, 'div', '');
      list.style.cssText = 'overflow-y:auto;max-height:min(38vh,330px);margin:10px 0;overscroll-behavior:contain';
      list.tabIndex = 0;
      list.setAttribute('aria-label','Student scores');
      const counts = add(body,'strong','');
      counts.className = 'lf-count';
      counts.setAttribute('role','status');
      const update = () => {
        const fills = review.ready.filter(row => selected.has(row)).length;
        const edits = selected.size - fills;
        counts.textContent = fills + ' new · ' + edits + ' replacement' + (edits === 1 ? '' : 's') +
          ' · ' + review.skips.length + ' skipped';
        confirm.disabled = !selected.size;
        confirm.style.opacity = confirm.disabled ? '0.55' : '1';
      };
      const group = (title, rows, kind) => {
        if (!rows.length) return;
        const heading = add(list,'strong',title + ' (' + rows.length + ')');
        heading.style.cssText = 'display:block;background:#e4f0e6;padding:7px;border-radius:6px;font-size:14px';
        for (const row of rows) {
          const line = add(list,kind ? 'label' : 'div','');
          line.style.cssText = 'display:flex;gap:8px;align-items:center;padding:9px 5px;border-bottom:1px solid #e7e1d3';
          if (kind) {
            const choice = add(line,'input','');
            choice.type = 'checkbox';
            choice.className = 'lf-' + kind;
            choice.checked = selected.has(row);
            choice.style.cssText = 'accent-color:#103e3c;flex:none;width:18px;height:18px';
            choice.onclick = event => {
              if (!event.isTrusted) { event.preventDefault(); return; }
              if (choice.checked) selected.add(row);
              else selected.delete(row);
              update();
            };
            line.style.cursor = 'pointer';
          }
          add(line,'span',row.name).style.flex = '1';
          const detail = row.reason || (kind ? (row.before || 'Blank') + ' → ' + row.score : row.before);
          add(line,'strong',detail).style.cssText = 'max-width:50%;font-variant-numeric:tabular-nums;text-align:right';
        }
      };
      add(body,'div','Current → proposed score. Check each grade you want to replace.').style.fontSize = '14px';
      body.insertBefore(body.lastChild,list);
      group('Existing grades',review.replacements,'replace');
      group('New grades',review.ready,'new');
      group('Already the same',review.unchanged);
      group('Skipped',review.skips);
      add(body,'div','Check the form before you save in OptionC.').style.fontSize = '14px';
      const confirm = button(body, 'lf-confirm', 'Apply selected scores', () => {
        clearTimeout(expiry);
        confirm.disabled = true;
        const snapshot = {raw, page, decisions, expires, review};
        const {writes, error} = validateSelected(snapshot, inspect(), selected, Date.now());
        if (error) return paste(error);
        const changed = [];
        let replaced = 0;
        for (const {box, name, before, score} of writes) {
          try {
            if (!box.isConnected || box.value !== before || !table.contains(box)) break;
            box.value = score;
            if (box.value !== score) break;
            changed.push(name);
            if (before !== '') replaced++;
            box.style.background = '#fff0cb';
          } catch { break; }
        }
        body.replaceChildren();
        if (changed.length !== writes.length) {
          add(body,'strong','Stopped because OptionC did not accept a score. Check every entry before saving.');
          add(body,'p','Verified changes · ' + (changed.join(', ') || 'None'));
        } else {
          add(body,'strong','Filled ' + (changed.length - replaced) + ' · Replaced ' + replaced);
        }
        add(body,'p','These changes are unsaved. Check the highlighted scores, then click Save Grades in OptionC.');
        cancel.textContent = 'Close';
        cancel.focus();
      });
      update();
      back();
    };
    render();
  };
  panel.onkeydown = e => { if (e.key === 'Escape') close(); };
  doc.body.appendChild(panel);
  paste();
}

export const READER_FILL_SOURCE = 'function readerFill(){' +
  [compareFillTarget, reviewedFillPlan, validateSelected, reviewedFill].map(fn => fn.toString()).join(' ') +
  'return reviewedFill(reviewedFillPlan);}';
