// Reads the report tab once, when the teacher clicks Lulia for Chrome.
// chrome.scripting.executeScript sends this one function into the tab on its
// own, so everything it uses lives inside it. It reads text only: the page's
// headings, the filter labels it can see and the cells of its largest table.
// It sends nothing anywhere; the popup decides what happens next.
export function readReportPage(doc = document, fingerprint) {
  if (fingerprint && !globalThis.__luliaSchoolSafety?.isCurrent(fingerprint)) return {safetyChanged:true};
  doc ||= document;
  const MAX_ROWS = 400;
  const MAX_COLUMNS = 120;
  const MAX_TEXT = 200;
  const MAX_HEADINGS = 12;
  const MAX_FIELDS = 24;
  const SKIP = new Set(['script', 'style', 'noscript', 'template', 'svg', 'iframe', 'object', 'canvas', 'head']);
  const ARIA_CELLS = new Set(['cell', 'gridcell', 'columnheader', 'rowheader']);
  const FIELD = /^(class|class name|roster|classroom|group|section|date range|dates?|time period|time range|period|skill|topic|quiz|assignment|activity|student|students|class size|students assessed|filter|grade|subject)$/i;
  const LABELLED_LINE = /^([A-Za-z][A-Za-z ]{0,30}?)\s*:\s*(\S.*)$/;

  const clean = (text) => String(text ?? '').replace(/\s+/g, ' ').trim();
  const short = (text) => clean(text).slice(0, MAX_TEXT);
  const tagOf = (el) => String(el?.tagName ?? '').toLowerCase();
  const attr = (el, name) => el?.getAttribute?.(name) ?? null;
  const roleOf = (el) => String(attr(el, 'role') ?? '').toLowerCase().trim();
  const shown = (el) => typeof el?.checkVisibility !== 'function' || el.checkVisibility({ visibilityProperty: true });
  const textOf = (el) => (el && shown(el) ? short(el.innerText ?? el.textContent) : '');
  const label = (text) => short(text).replace(/\s*:$/, '');
  const isTable = (el) => (tagOf(el) === 'table' && !['presentation', 'none'].includes(roleOf(el)))
    || ['table', 'grid', 'treegrid'].includes(roleOf(el));

  function walk(root, visit) {
    const stack = [root];
    while (stack.length) {
      const el = stack.pop();
      if (!el || SKIP.has(tagOf(el)) || visit(el) === false) continue;
      const kids = el.children ?? [];
      for (let index = kids.length - 1; index >= 0; index -= 1) stack.push(kids[index]);
    }
  }

  function rowCells(row, html) {
    const cells = [];
    let valid = true;
    let next = Number(attr(row, 'aria-colindex') ?? 1);
    (function visit(el) {
      for (const child of el.children ?? []) {
        const tag = tagOf(child);
        if (SKIP.has(tag)) continue;
        const role = roleOf(child);
        const cell = html ? tag === 'td' || tag === 'th' : ARIA_CELLS.has(role);
        if (!cell) {
          if (!html) visit(child);
          continue;
        }
        const column = Number(attr(child, 'aria-colindex') ?? next);
        const span = Number(attr(child, 'colspan') ?? attr(child, 'aria-colspan') ?? 1);
        const rowSpan = Number(attr(child, 'rowspan') ?? attr(child, 'aria-rowspan') ?? 1);
        if (!Number.isSafeInteger(column) || column < next || column < 1 ||
            !Number.isSafeInteger(span) || span < 1 || rowSpan !== 1) {
          valid = false;
          continue;
        }
        const header = html ? tag === 'th' && !/^row/i.test(attr(child, 'scope') ?? '') : role === 'columnheader';
        next = column + span;
        // Keep holes, including hidden cells, in their original columns.
        // Reserve one extra slot so readTable can flag a truncated grid.
        cells.length = Math.min(next - 1, MAX_COLUMNS + 1);
        if (column <= MAX_COLUMNS) cells[column - 1] = { text: textOf(child), header };
      }
    })(row);
    return valid ? cells : null;
  }

  function readTable(table) {
    const html = tagOf(table) === 'table';
    const rows = [];
    (function visit(el, inHead) {
      for (const child of el.children ?? []) {
        const tag = tagOf(child);
        if (SKIP.has(tag) || isTable(child)) continue;
        if (html ? tag === 'tr' : roleOf(child) === 'row') {
          if (shown(child)) rows.push({ cells: rowCells(child, html), head: inHead });
          continue;
        }
        visit(child, inHead || tag === 'thead');
      }
    })(table, false);
    if (rows.some((row) => !row.cells)) return null;
    const width = Math.min(MAX_COLUMNS, rows.reduce((max, row) => Math.max(max, row.cells.length), 0));
    if (rows.length < 2 || width < 2) return null;
    const allHeaders = (row) => row.cells.length > 0 && row.cells.every((cell) => cell.header);
    let headerIndex = 0;
    if (rows.some((row) => row.head)) {
      headerIndex = rows.findLastIndex((row) => row.head);
    } else {
      while (headerIndex < rows.length && allHeaders(rows[headerIndex])) headerIndex += 1;
      headerIndex = Math.max(0, headerIndex - 1);
    }
    const line = (row) => Array.from({ length: width }, (_, index) => row.cells[index]?.text ?? '');
    const headers = line(rows[headerIndex]);
    const same = (values) => values.every((value, index) => value === headers[index]);
    const body = rows.filter((row, index) => index > headerIndex && !row.head).map(line)
      .filter((values) => values.some(Boolean) && !same(values));
    const filled = [headers, ...body].reduce((sum, values) => sum + values.filter(Boolean).length, 0);
    if (!body.length) return null;
    return {
      headers,
      rows: body.slice(0, MAX_ROWS),
      cut: body.length > MAX_ROWS || rows.some((row) => row.cells.length > MAX_COLUMNS)
        || Number(attr(table, 'aria-rowcount')) > rows.length || Number(attr(table, 'aria-colcount')) > width,
      filled,
    };
  }

  const root = doc.body ?? doc.documentElement;
  const tables = [];
  const headingElements = [];
  const selects = [];
  const pairs = [];
  const byId = new Map();
  const labelFor = new Map();
  walk(root, (el) => {
    const tag = tagOf(el);
    const id = attr(el, 'id');
    if (id && !byId.has(id)) byId.set(id, el);
    if (isTable(el)) tables.push(el);
    if (/^h[1-4]$/.test(tag) || roleOf(el) === 'heading') headingElements.push(el);
    if (tag === 'label' && attr(el, 'for') && !labelFor.has(attr(el, 'for'))) labelFor.set(attr(el, 'for'), el);
    if (tag === 'select') selects.push(el);
    if (tag === 'dl') {
      let term = null;
      for (const child of el.children ?? []) {
        if (tagOf(child) === 'dt') term = child;
        else if (tagOf(child) === 'dd' && term) pairs.push([textOf(term), textOf(child)]);
      }
    }
    return undefined;
  });

  let best = null;
  let bestTable = null;
  for (const table of tables) {
    if (!shown(table)) continue;
    const read = readTable(table);
    if (read && (!best || read.filled > best.filled)) {
      best = read;
      bestTable = table;
    }
  }
  const inTable = new Set();
  if (bestTable) walk(bestTable, (el) => { inTable.add(el); });

  const headings = [];
  for (const el of headingElements) {
    const text = inTable.has(el) ? '' : textOf(el);
    if (text && text.length <= 160 && !headings.includes(text)) headings.push(text);
    if (headings.length >= MAX_HEADINGS) break;
  }

  const fields = [];
  function addField(name, value) {
    const key = label(name);
    const text = short(value);
    if (!FIELD.test(key) || !text || fields.length >= MAX_FIELDS) return;
    if (!fields.some((field) => field.label === key && field.value === text)) fields.push({ label: key, value: text });
  }
  for (const select of selects) {
    if (!shown(select) || inTable.has(select)) continue;
    const labelledBy = String(attr(select, 'aria-labelledby') ?? '').split(/\s+/).filter(Boolean)
      .map((id) => textOf(byId.get(id))).join(' ');
    const name = attr(select, 'aria-label') || labelledBy || textOf(labelFor.get(attr(select, 'id')));
    const options = Array.from(select.children ?? []).filter((child) => tagOf(child) === 'option');
    const chosen = select.selectedOptions?.[0] ?? options.find((option) => attr(option, 'selected') !== null) ?? options[0];
    addField(name, chosen?.text ?? chosen?.textContent);
  }
  for (const [name, value] of pairs) addField(name, value);
  for (const line of String(root?.innerText ?? '').split(/\n+/)) {
    const match = clean(line).match(LABELLED_LINE);
    if (match) addField(match[1], match[2]);
  }

  return {
    title: short(doc.title),
    headings,
    fields,
    table: best ? { headers: best.headers, rows: best.rows } : null,
    cut: Boolean(best?.cut),
  };
}
