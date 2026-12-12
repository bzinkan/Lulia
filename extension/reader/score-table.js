// Runs only after a toolbar click, in Chrome's isolated world.
(() => {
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
      && ![...cells[index].querySelectorAll('input,textarea,select')].some(shown)) ? [index] : []);
    if (indexes.length < 2) return null;

    const region = table.closest('section,main,[role="region"]') || table.parentElement;
    const nextPage = [...region.querySelectorAll('button,a,[role="button"]')].some(button => shown(button)
      && !button.matches(':disabled,[aria-disabled="true"]')
      && [button.getAttribute('aria-label'), button.getAttribute('title'), button.innerText]
        .some(label => /^(?:next|next page)\s*[›»→]?$/i.test(label?.trim() || '')));
    const rowCount = Number(table.getAttribute('aria-rowcount'));
    const partial = nextPage || rowCount === -1 || rowCount > body.length + 1
      || Number(body.at(-1).getAttribute('aria-rowindex')) > body.length + 1;
    return { headers, indexes, rows, partial, shape: JSON.stringify([headers, columns]) };
  }

  globalThis.luliaCloseScoreTable?.();
  const tables = [...document.querySelectorAll(selector)].filter(table => !table.parentElement?.closest(selector) && shown(table));
  if (!tables.length) return 'no-score-table';

  const host = document.createElement('lulia-score-table');
  host.style.cssText = 'all:initial;position:fixed;z-index:2147483647;right:14px;top:14px;max-width:calc(100vw - 28px)';
  const shadow = host.attachShadow({ mode: 'closed' });
  const style = document.createElement('style');
  style.textContent = 'section{box-sizing:border-box;width:min(355px,calc(100vw - 28px));max-height:calc(100vh - 28px);overflow:auto;border:1px solid #986f57;border-radius:14px;background:#fff8ef;color:#37251d;padding:16px;box-shadow:0 6px 28px #28170e44;font:15px/1.4 system-ui}h2{font-size:19px;margin:0 0 8px}p,ul{margin:7px 0}label{display:block;margin:8px 0}input:not([type=checkbox]),select{display:block;width:100%;box-sizing:border-box}button,select,input{font:inherit;color:inherit;padding:5px;margin:2px 4px 2px 0}button{cursor:pointer}button[type=submit]{background:#863f30;border:0;border-radius:6px;color:white;padding:7px 11px}button:disabled{opacity:.6}a{color:#753929} [hidden]{display:none!important}';
  shadow.append(style);
  const panel = document.createElement('section');
  panel.setAttribute('aria-label', 'Lulia score table');
  shadow.append(panel);
  document.documentElement.append(host);
  function close() {
    host.remove();
    delete globalThis.luliaCloseScoreTable;
  }
  globalThis.luliaCloseScoreTable = close;
  function node(tag, label, parent = panel) {
    const el = document.createElement(tag);
    el.textContent = label;
    parent.append(el);
    return el;
  }
  function button(label, callback, parent = panel) {
    const el = node('button', label, parent);
    el.type = 'button';
    el.addEventListener('click', event => { if (event.isTrusted) callback(); });
    return el;
  }
  function field(parent, label, tag, attrs = {}) {
    const wrapper = node('label', label, parent);
    const control = node(tag, '', wrapper);
    for (const [name, value] of Object.entries(attrs)) control.setAttribute(name, value);
    return control;
  }
  const choice = (select, value, label) => { select.add(new Option(label, value)); };
  const heading = node('h2', 'Lulia Reader');
  panel.addEventListener('keydown', (event) => { if (event.key === 'Escape' && event.isTrusted) close(); });
  const start = button('Read a score table', openPicker);
  button('Cancel', close);
  const explanation = node('p', 'Choose the names and scores you want to bring into Lulia.');
  const help = node('a', 'Import a file in Lulia');
  help.href = 'https://lulialessonlab.com/grades?view=gradebook';
  help.target = '_blank';
  help.rel = 'noopener noreferrer';
  start.focus();

  function openPicker() {
    start.remove();
    heading.textContent = 'Read a score table';
    explanation.textContent = 'Select one table and one assignment.';
    const tableChoice = field(panel, 'Score table', 'select', { name: 'table' });
    choice(tableChoice, '', 'Choose a table');
    for (const [i, table] of tables.slice(0, 30).entries()) {
      const caption = table.caption && shown(table.caption) ? cellText(table.caption) : table.getAttribute('aria-label');
      choice(tableChoice, String(i), 'Table ' + (i + 1) + (caption ? ' · ' + caption.slice(0, 65) : ''));
    }
    const details = node('div', '');
    const note = node('p', '');
    note.setAttribute('role', 'status');
    tableChoice.addEventListener('change', async event => {
      if (!event.isTrusted) return;
      details.replaceChildren();
      note.textContent = '';
      if (!tableChoice.value) return;
      const table = tables[Number(tableChoice.value)];
      const current = inspect(table);
      if (!current) {
        note.textContent = 'Lulia could not line up this table. Try another table or import its file.';
        return;
      }
      const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(current.shape));
      const fingerprint = [...new Uint8Array(digest)].map(n => n.toString(16).padStart(2, '0')).join('');
      const preference = await chrome.runtime.sendMessage({ type: 'score-table-layout', fingerprint }).catch(() => null);
      if (!host.isConnected || tables[Number(tableChoice.value)] !== table || details.childNodes.length) return;
      drawMapping(details, note, table, current, fingerprint, preference?.layout);
    });
    tableChoice.focus();
  }

  function drawMapping(parent, note, table, current, fingerprint, saved) {
    const form = node('form', '', parent);
    const student = field(form, 'Student names', 'select', { name: 'student', required: '' });
    const score = field(form, 'Assignment scores', 'select', { name: 'score', required: '' });
    choice(student, '', 'Choose the name column');
    choice(score, '', 'Choose the score column');
    for (const index of current.indexes) {
      const label = 'Column ' + (index + 1) + ' · ' + current.headers[index];
      choice(student, index, label);
      choice(score, index, label);
    }
    const title = field(form, 'Assignment name', 'input', { maxlength: '120', required: '' });
    const mode = field(form, 'Scores are', 'select', { name: 'mode', required: '' });
    choice(mode, '', 'Choose how to read the scores');
    choice(mode, 'points', 'Points');
    choice(mode, 'percent', 'Percentages');
    const maximum = field(form, 'Points possible (leave blank if written as 8/10)', 'input',
      { name: 'maximum', inputmode: 'decimal', 'aria-label': 'Points possible' });
    const remember = field(form, 'Remember these columns ', 'input', { type: 'checkbox' });
    if (saved) {
      student.value = String(saved.student);
      score.value = String(saved.score);
      mode.value = saved.mode;
      const forget = button('Forget saved columns', async () => {
        const result = await chrome.runtime.sendMessage({ type: 'score-table-forget', fingerprint }).catch(() => null);
        if (result?.error || !result) note.textContent = result?.error || 'Lulia could not clear the saved columns.';
        else {
          forget.remove();
          remember.checked = false;
          note.textContent = 'Saved columns cleared.';
        }
      }, form);
    }
    const count = node('p', current.rows.length + ' rows found. The Reader uses rows displayed on this page.', form);
    if (current.partial) node('p', 'This report shows part of the class. Use its full export to import all students.', form);
    const sample = node('ul', '', form);
    sample.setAttribute('aria-label', 'Sample student scores');
    const submit = node('button', 'Review in Lulia', form);
    submit.type = 'submit';
    let snapshot;
    let lastHeading = '';
    const selection = (view) => view.rows.map(cells => [
      cellText(cells[Number(student.value)]).slice(0, 121), cellText(cells[Number(score.value)]).slice(0, 81),
    ]);
    function update() {
      maximum.parentElement.hidden = mode.value !== 'points';
      sample.replaceChildren();
      snapshot = undefined;
      submit.disabled = !student.value || !score.value || student.value === score.value || !mode.value;
      if (!score.value) return;
      const newHeading = current.headers[Number(score.value)];
      if (!title.value || title.value === lastHeading) title.value = newHeading;
      lastHeading = newHeading;
      if (!student.value || student.value === score.value) return;
      snapshot = selection(current);
      for (const [name, raw] of snapshot.slice(0, 3)) node('li', (name || 'Blank name') + ' · ' + (raw || 'Blank score'), sample);
    }
    form.addEventListener('change', event => {
      if (event.isTrusted && [student, score, mode].includes(event.target)) update();
    });
    update();
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (!event.isTrusted || !snapshot || submit.disabled) return;
      const fresh = inspect(table);
      if (location.href !== originalUrl || !fresh || fresh.shape !== current.shape
        || fresh.partial !== current.partial || JSON.stringify(selection(fresh)) !== JSON.stringify(snapshot)) {
        note.textContent = 'The report changed. Click the Reader again to select the current table.';
        return;
      }
      note.textContent = '';
      submit.disabled = true;
      const layout = { student: Number(student.value), score: Number(score.value), mode: mode.value };
      const response = await chrome.runtime.sendMessage({
        type: 'score-table-review', fingerprint, layout, remember: remember.checked,
        selection: { title: title.value, rows: snapshot, mode: mode.value, maximum: maximum.value, partial: current.partial },
      }).catch(() => null);
      if (response && !response.error) close();
      else {
        submit.disabled = false;
        note.textContent = response?.error || 'Lulia could not open. Click the Reader again or import a file.';
      }
    });
    count.setAttribute('role', 'status');
  }
  return 'score-table-ready';
})();
