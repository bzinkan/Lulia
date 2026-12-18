// Runs only after a toolbar click, in Chrome's isolated world.
export function scoreTablePicker(logo) {
  const selector = 'table,[role="table"],[role="grid"]';
  const hidden = '[hidden],[inert],[aria-hidden="true"]';
  const excluded = selector + ',input,select,textarea,script,style,template';
  const maxRows = 300;
  const originalUrl = location.href;
  const text = (value) => value.trim().replace(/\s+/g, ' ');
  const shown = (element) => !element.closest(hidden)
    && element.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });

  function cellText(cell) {
    if (!shown(cell)) return '';
    let remaining = 500;
    function visibleText(node, depth) {
      if (--remaining <= 0 || depth > 30) return '';
      if (node.nodeType === Node.TEXT_NODE) return node.textContent;
      if (!(node instanceof Element) || node.matches(excluded) || node.closest(hidden)) return '';
      const style = getComputedStyle(node);
      if (style.display !== 'contents' && !shown(node)) return '';
      if (style.visibility !== 'visible' || style.opacity === '0') return '';
      if (node.tagName === 'BR') return ' ';
      const value = childrenText(node, depth + 1);
      return /^(?:block|flex|grid|flow-root|list-item|table)/.test(style.display) ? ' ' + value + ' ' : value;
    }
    function childrenText(element, depth) {
      let value = '';
      for (const node of element.childNodes) {
        if (remaining <= 0) break;
        value += visibleText(node, depth);
      }
      return value;
    }
    const value = childrenText(cell, 0);
    return remaining <= 0 ? '' : text(value);
  }

  function getRows(table) {
    if (table instanceof HTMLTableElement) return [...table.rows].filter(row => !row.closest('tfoot') && shown(row));
    return [...table.querySelectorAll('[role="row"]')].filter(row => row.closest(selector) === table && shown(row));
  }

  function getCells(row, table) {
    if (row instanceof HTMLTableRowElement) return [...row.cells];
    return [...row.querySelectorAll('[role="columnheader"],[role="rowheader"],[role="gridcell"],[role="cell"]')]
      .filter(cell => cell.closest('[role="row"]') === row && cell.closest(selector) === table);
  }

  const unmerged = (cell) => cell.colSpan !== undefined
    ? cell.colSpan === 1 && cell.rowSpan === 1
    : ['aria-colspan', 'aria-rowspan'].every(attr => !cell.hasAttribute(attr) || cell.getAttribute(attr) === '1');

  function reportCaption(table) {
    const caption = table.caption && cellText(table.caption);
    if (caption) return caption.slice(0, 120);
    const previous = table.previousElementSibling;
    if (!previous?.matches('h1,h2,h3,[role="heading"]')) return '';
    const label = cellText(previous);
    if (label.length > 120 || /[<>@]|https?:|password|token=/i.test(label)
      || !/\b(?:quiz|exam|test|assessment|assignment|homework|practice|worksheet|exit ticket)\b/i.test(label)) return '';
    return label.replace(/\s+(?:results|scores)$/i, '');
  }

  function inspect(table) {
    if (!table.isConnected || !shown(table)) return null;
    const [first, ...body] = getRows(table);
    if (!first || !body.length || body.length > maxRows || table.querySelector('thead > tr:nth-child(2)')) return null;
    const heads = getCells(first, table);
    if (heads.length < 2 || heads.length > 80 || !heads.every(unmerged)) return null;
    const headers = heads.map(cell => cell.matches('th:not([scope="row"]),[role="columnheader"]')
      ? cellText(cell).slice(0, 120) : '');
    const rows = body.map(row => getCells(row, table));
    const columns = heads.map((cell, i) => cell.getAttribute('aria-colindex') || String(i + 1));
    if (rows.some(cells => cells.length !== heads.length || !cells.every(unmerged))) return null;
    const indexes = headers.flatMap((heading, index) => heading && rows.every(cells => shown(cells[index])
      && (cells[index].getAttribute('aria-colindex') || String(index + 1)) === columns[index]
      && !cells[index].isContentEditable && ![...cells[index].querySelectorAll('input,textarea,select,[contenteditable]')].some(shown)) ? [index] : []);
    if (indexes.length < 2) return null;

    const region = table.closest('section,main,[role="region"]') || table.parentElement;
    const nextPage = [...region.querySelectorAll('button,a,[role="button"]')].some(button => shown(button)
      && !button.matches(':disabled,[aria-disabled="true"]')
      && [button.getAttribute('aria-label'), button.getAttribute('title'), button.innerText]
        .some(label => /^(?:next|next page)\s*[›»→]?$/i.test(label?.trim() || '')));
    const rowCount = Number(table.getAttribute('aria-rowcount'));
    const partial = nextPage || rowCount === -1 || rowCount > body.length + 1
      || Number(body.at(-1).getAttribute('aria-rowindex')) > body.length + 1;
    const caption = reportCaption(table);
    const resultsPage = /(?:^|\/)(?:reports?|results?|grades?|gradebook)(?:\/|$)/i.test(location.pathname)
      || /\b(?:scores?|grades?|results?|quiz|assessment)\b/i.test(caption);
    return { headers, indexes, rows, partial, caption, resultsPage, shape: JSON.stringify([headers, columns]) };
  }

  globalThis.luliaCloseScoreTable?.();
  const blocked = () => location.href !== originalUrl || document.querySelector('input[type="password"]');
  if (blocked()) return 'no-score-table';
  const tables = [...document.querySelectorAll(selector)].filter(table => !table.parentElement?.closest(selector) && shown(table));
  if (!tables.length) return 'no-score-table';

  const previous = document.activeElement;
  const host = document.createElement('lulia-score-table');
  const shadow = host.attachShadow({ mode: 'closed' });
  const style = document.createElement('style');
  style.textContent = `
    :host{all:initial!important;position:fixed!important;z-index:2147483647!important;right:14px!important;top:14px!important;
      width:min(361px,100vw - 28px)!important;color-scheme:light!important;direction:ltr!important}
    *{box-sizing:border-box}
    [hidden],p:empty,ul:empty{display:none!important}
    section{max-height:calc(100dvh - 28px);overflow:auto;overscroll-behavior:contain;overflow-wrap:anywhere;
      border-radius:18px;background:#fffaf0;color:#153b39;font:14px/1.4 "Segoe UI",sans-serif;
      box-shadow:0 9px 23px -12px #22414044,0 2px 4px #123b3910,0 0 0 1px #0e383726}
    header{padding:12px 18px 16px;background:#103e3c;color:#fff9ec}
    header div{display:flex;align-items:center;gap:8px;font-size:16px;font-weight:700}
    header svg{width:20px;height:27.5px}
    h2{font:26px/1.1 Georgia,serif;margin:8px 0 0}
    main{padding:14px 17px 17px}
    p{margin:8px 0}
    label{display:block;font-weight:600;min-width:0;margin:0 0 10px}
    select,input,button{font:inherit;color:inherit}
    h2:focus-visible{outline:none}
    button,select,summary,input[type=checkbox]{cursor:pointer}
    input:not([type=checkbox]),select{display:block;width:100%;margin-top:4px;border:1px solid #96b7ab;
      background:#fff;color:#133f39;border-radius:9px;padding:8px;font-size:15px;font-weight:400;text-overflow:ellipsis}
    :focus-visible{outline:3px solid #d59b32;outline-offset:2px}
    button{background:none;border:0;padding:0;color:#136154;font-weight:600}
    header button{color:inherit;font:24px/1 sans-serif;width:32px;height:32px;border-radius:50%;margin-left:auto;margin-right:-6px}
    header button:hover{background:#ffffff24}
    .fallback button[type=submit]{display:none}
    .fallback a{display:block;text-decoration:none;border-radius:12px;padding:11px;background:#103e3c;color:white;font-weight:600}
    button[type=submit]{display:block;width:100%;border-radius:12px;padding:11px;background:#103e3c;color:white;font-size:15px}
    button:disabled{opacity:.5;cursor:default}
    button[type=submit]:enabled:hover{background:#195a54}
    summary,a{color:#165f55}
    summary{font-weight:600;padding:5px 0 10px}
    details{margin-top:9px}
    [role=alert],.partial{color:#86311e}
    .scale{display:flex;gap:10px;flex-wrap:wrap}
    .scale label{flex:1 1 128px}
    .sample{padding:11px 13px;border-radius:12px;background:#e5f1e8;color:#194b42}
    .sample p{font-weight:600;margin:0 0 4px}
    ul{padding:0;list-style:none;margin:0}
    li{display:flex;gap:12px;justify-content:space-between;padding:3px 0}
    li b{font-variant-numeric:tabular-nums}
    input[type=checkbox]{accent-color:#103e3c;vertical-align:middle}
    footer{text-align:center;margin-top:11px}
  `;
  shadow.append(style);
  const panel = document.createElement('section');
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-label', 'Lulia score table');
  shadow.append(panel);
  document.documentElement.append(host);
  let pending = false;

  function close() {
    if (globalThis.luliaCloseScoreTable !== close) return;
    host.remove();
    delete globalThis.luliaCloseScoreTable;
    if (previous?.isConnected) previous.focus({ preventScroll: true });
  }
  globalThis.luliaCloseScoreTable = close;
  function node(parent, tag, label = '', attrs = {}) {
    const el = document.createElement(tag);
    el.textContent = label;
    for (const [name, value] of Object.entries(attrs)) el.setAttribute(name, value);
    parent.append(el);
    return el;
  }
  function on(el, type, run) {
    el.addEventListener(type, event => {
      if (event.isTrusted && !pending && host.isConnected) return run(event);
    });
  }
  function field(parent, label, name, tag = 'select', attrs = {}) {
    return node(node(parent, 'label', label), tag, '', { name, ...attrs });
  }
  function choices(select, prompt, items) {
    select.replaceChildren(new Option(prompt, ''));
    for (const [value, label] of items) select.add(new Option(label, value));
  }
  const bar = node(panel, 'header');
  const brand = node(bar, 'div');
  if (logo) {
    const image = new DOMParser().parseFromString(logo, 'image/svg+xml');
    const mark = document.importNode(image.documentElement, true);
    mark.setAttribute('aria-hidden', 'true');
    brand.append(mark);
  }
  node(brand, 'span', 'Lulia Reader');
  const cancel = node(brand, 'button', '×', { 'aria-label': 'Close' });
  on(cancel, 'click', close);
  on(panel, 'keydown', event => {
    if (event.key === 'Escape') { event.stopPropagation(); close(); }
  });
  const heading = node(bar, 'h2', 'Review scores', { tabindex: '-1' });
  const main = node(panel, 'main');
  const help = node(node(main, 'footer'), 'a', 'Import a file in Lulia', {
    href: 'https://lulialessonlab.com/grades?view=gradebook', target: '_blank', rel: 'noopener noreferrer',
  });

  const reports = [];
  for (const table of tables.slice(0, 30)) {
    const view = inspect(table);
    if (!view) continue;
    const found = recognizeScores(view, index => view.rows.map(row => cellText(row[index])));
    reports.push({ table, view, found });
  }
  if (!reports.length || tables.length > 30) {
    main.className = 'fallback';
    main.prepend(node(main, 'p', 'Open a report with student names and scores in a single list, or import the full file.'));
    cancel.focus();
    return 'score-table-ready';
  }

  const candidates = reports.filter(report => report.found.assignments.length);
  const body = node(main, 'div');
  main.prepend(body);
  const hint = node(body, 'p', '', { role: 'status' });
  const assignment = field(body, 'Assignment', 'assignment');
  const preview = node(body, 'div', '', { class: 'sample' });
  const count = node(preview, 'p');
  const sample = node(preview, 'ul', '', { 'aria-label': 'Sample student scores' });
  const partial = node(body, 'p', '', { class: 'partial' });
  const edit = node(body, 'details');
  node(edit, 'summary', 'Adjust columns');
  const multiple = candidates.length > 1;
  const report = field(multiple ? body : edit, 'Report', 'table');
  if (multiple) body.prepend(report.parentElement);
  else report.parentElement.hidden = reports.length < 2;
  choices(report, 'Choose a report', reports.map(({ view, found }, i) => {
    const labels = found.assignments.map(item => view.headers[item.index]);
    const title = view.caption || (labels.length ? labels : view.indexes.map(j => view.headers[j])).slice(0, 3).join(' · ');
    return [i, title + ' · ' + view.rows.length + (view.rows.length === 1 ? ' row' : ' rows')];
  }));
  const student = field(edit, 'Student names', 'student');
  const score = field(edit, 'Scores', 'score');
  const remember = field(edit, 'Remember these columns ', 'remember', 'input', { type: 'checkbox' });
  const forget = node(edit, 'button', 'Forget saved columns');
  const fields = node(body, 'div');
  const title = field(fields, 'Assignment name', 'title', 'input', { maxlength: '120', autocomplete: 'off', placeholder: 'Enter assignment name' });
  const scale = node(fields, 'div', '', { class: 'scale' });
  const mode = field(scale, 'Scores are', 'mode');
  choices(mode, 'Choose a scale', [['points', 'Points'], ['percent', 'Percentages']]);
  const maximum = field(scale, 'Points possible', 'maximum', 'input', { inputmode: 'decimal', autocomplete: 'off' });
  const note = node(body, 'p', '', { role: 'alert' });
  const submit = node(body, 'button', 'Review in Lulia', { type: 'submit' });

  function fallback(needed) {
    main.classList.toggle('fallback', needed);
    hint.textContent = needed ? 'Reader couldn’t match names to scores. Import the full report file.'
      : active?.saved ? 'Using your saved columns.' : '';
  }
  let active, snapshot, format;
  function selection(view) {
    return view.rows.map(cells => [
      cellText(cells[Number(student.value)]).slice(0, 121), cellText(cells[Number(score.value)]).slice(0, 81),
    ]);
  }
  function validate() {
    const points = mode.value === 'points';
    maximum.parentElement.hidden = !points;
    const limit = maximum.value.trim();
    const badLimit = points && (!/^\d{1,6}(?:\.\d{1,6})?$/.test(limit) || Number(limit) <= 0 || Number(limit) > 1000);
    if (!snapshot) return;
    const wrongMode = mode.value && format.mode && mode.value !== format.mode;
    const wrongLimit = points && format.maximum && Number(limit) !== Number(format.maximum);
    if (format.conflict) note.textContent = 'These scores use different scales or totals. Choose another assignment or import the full file.';
    else if (!format.numeric) note.textContent = 'Choose scores with at least one number, or import the full file.';
    else if (wrongMode) note.textContent = 'Choose the scale shown in the report.';
    else if (wrongLimit) note.textContent = 'The report shows ' + format.maximum + ' points possible.';
    else if (badLimit && limit) note.textContent = 'Enter a number greater than zero and up to 1,000.';
    else note.textContent = '';
    submit.disabled = !!note.textContent || !title.value.trim() || !mode.value || badLimit;
  }
  function update() {
    note.textContent = '';
    sample.replaceChildren();
    snapshot = undefined;
    assignment.value = score.value;
    preview.hidden = fields.hidden = submit.disabled = true;
    fallback(!student.value || (!score.value && assignment.parentElement.hidden));
    if (!student.value || !score.value || student.value === score.value) {
      if (student.value && student.value === score.value) note.textContent = 'Choose different columns for names and scores.';
      return;
    }
    const { view, found, saved } = active;
    snapshot = selection(view);
    format = found.describe(Number(score.value), snapshot.map(row => row[1]));
    const matched = saved && Number(score.value) === saved.score && Number(student.value) === saved.student;
    title.value = format.title;
    mode.value = format.mode || (!format.conflict && matched ? saved.mode : '');
    maximum.value = format.maximum;
    preview.hidden = fields.hidden = false;
    count.textContent = view.rows.length + (view.rows.length === 1 ? ' row' : ' rows') + ' on this page';
    for (const [name, raw] of snapshot.slice(0, 3)) {
      const line = node(sample, 'li');
      node(line, 'span', name || 'Blank name');
      node(line, 'b', raw || 'Blank score');
    }
    validate();
  }

  async function chooseReport() {
    panel.removeAttribute('data-ready');
    active = null;
    snapshot = undefined;
    submit.disabled = true;
    assignment.parentElement.hidden = preview.hidden = fields.hidden = forget.hidden = true;
    student.parentElement.hidden = score.parentElement.hidden = remember.parentElement.hidden = true;
    remember.checked = false;
    note.textContent = hint.textContent = partial.textContent = '';
    if (blocked()) { note.textContent = 'The report changed. Click the Reader again to review the current report.'; return; }
    edit.hidden = multiple && !report.value;
    if (!report.value) { fallback(!multiple); return; }
    const entry = reports[Number(report.value)];
    const { view, found } = entry;
    const current = active = { ...entry };
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(view.shape));
    current.fingerprint = [...new Uint8Array(digest)].map(n => n.toString(16).padStart(2, '0')).join('');
    const preference = await chrome.runtime.sendMessage({ type: 'score-table-layout', fingerprint: current.fingerprint }).catch(() => null);
    if (!host.isConnected || active !== current) return;
    if (blocked()) return close();
    const saved = preference?.layout;
    if (saved && view.indexes.includes(saved.student) && view.indexes.includes(saved.score)
      && saved.student !== saved.score && ['points', 'percent'].includes(saved.mode)) current.saved = saved;
    forget.hidden = !saved;
    const columns = view.indexes.map(i => [i, 'Column ' + (i + 1) + ' · ' + view.headers[i]]);
    choices(student, 'Choose student names', columns);
    choices(score, 'Choose scores', columns);
    student.parentElement.hidden = score.parentElement.hidden = remember.parentElement.hidden = false;
    student.value = current.saved?.student ?? found.student ?? '';
    score.value = current.saved?.score ?? found.score ?? '';
    choices(assignment, 'Choose an assignment', found.assignments.map(item => [item.index, view.headers[item.index]]));
    assignment.parentElement.hidden = !found.assignments.length || (found.score !== null && score.value === String(found.score));
    if (view.partial) partial.textContent = 'This is part of the class. Import the full file to include everyone.';
    update();
    panel.setAttribute('data-ready', '');
  }

  on(report, 'change', chooseReport);
  on(assignment, 'change', () => { score.value = assignment.value; update(); });
  on(student, 'change', update);
  on(score, 'change', update);
  on(title, 'input', validate);
  on(mode, 'change', validate);
  on(maximum, 'input', validate);
  on(forget, 'click', async () => {
    const current = active;
    const result = await chrome.runtime.sendMessage({ type: 'score-table-forget', fingerprint: current.fingerprint }).catch(() => null);
    if (active !== current) return;
    if (!result || result.error) note.textContent = result?.error || 'Lulia could not clear the saved columns.';
    else {
      forget.hidden = true;
      remember.checked = false;
      current.saved = undefined;
      hint.textContent = 'Saved columns cleared.';
    }
  });
  on(submit, 'click', async () => {
    if (!snapshot || submit.disabled) return;
    const { table, view, fingerprint } = active;
    const fresh = blocked() ? null : inspect(table);
    if (!fresh || fresh.shape !== view.shape || fresh.caption !== view.caption
      || fresh.partial !== view.partial || !fresh.indexes.includes(Number(score.value)) || !fresh.indexes.includes(Number(student.value))
      || JSON.stringify(selection(fresh)) !== JSON.stringify(snapshot)) {
      note.textContent = 'The report changed. Click the Reader again to review the current report.';
      return;
    }
    note.textContent = '';
    pending = panel.inert = submit.disabled = true;
    const layout = { student: Number(student.value), score: Number(score.value), mode: mode.value };
    const response = await chrome.runtime.sendMessage({
      type: 'score-table-review', fingerprint, layout, remember: remember.checked,
      selection: { title: title.value, rows: snapshot, mode: mode.value, maximum: mode.value === 'points' ? maximum.value : '', partial: view.partial },
    }).catch(() => null);
    if (response && !response.error) close();
    else {
      pending = panel.inert = submit.disabled = false;
      note.textContent = response?.error || 'Lulia could not open. Click the Reader again or import a file.';
    }
  });
  const initial = candidates.length === 1 ? candidates[0] : reports.length === 1 ? reports[0] : null;
  report.value = initial ? String(reports.indexOf(initial)) : '';
  chooseReport();
  (multiple ? report : heading).focus({ preventScroll: true });
  return 'score-table-ready';
}
