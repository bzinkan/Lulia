// The panel and the requested import must use the same class. Some schools
// supply a label without an id, or a labelled combobox instead of a select.
// This function is also serialized into a single line for the explicit import.
export function optioncClassLabel() {
  const labels = new Set();
  const isClass = value => /^(?:class|section)\s*:?$/i.test(value?.trim());
  for (const element of document.querySelectorAll('select,[role="combobox"]')) {
    if (!element.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})
        || element.closest('[hidden],[inert],[aria-hidden="true"]')) continue;
    const labelled = element.getAttribute('aria-labelledby')?.split(/\s+/)
      .some(id => isClass(document.getElementById(id)?.innerText));
    const named = [element.id, element.name, element.getAttribute('formcontrolname')].some(id =>
      /^(?:ddl|sel|selected)?(?:class(?:section)?|section)(?:id)?$/i.test(id));
    if (!named && !labelled && !isClass(element.getAttribute('aria-label'))
        && !Array.from(element.labels || []).some(label => isClass(Array.from(label.childNodes)
          .filter(node => node.nodeType === 3).map(node => node.textContent).join(' ')))
        && !isClass(element.previousElementSibling?.innerText)) continue;
    const value = (element.selectedOptions
      ? element.selectedOptions.length === 1 && element.selectedOptions[0].textContent
      : element.getAttribute('aria-valuetext') || element.value || element.innerText);
    const text = value && value.trim().replace(/\s+/g, ' ');
    if (text && text.length <= 160 && !/[<>@]|https?:|password|token=/i.test(text)
        && !/^(?:all|select|choose)(?: a)? (?:classes|class|section)$/i.test(text)) labels.add(text);
  }
  return labels.size === 1 ? [...labels][0] : '';
}

// Embedded as one line in Reader's explicit OptionC import action. A null result
// lets the legacy reader try its named Student column. An empty list means an
// overview was found but could not safely be read. Never guess at column offsets.
export function readOptioncOverview(tables, { visible, shown, text, dateOf, report, summary, status }) {
  if (!/^\/gradebook\/?$/i.test(location.pathname)) return null;
  const visibleTables = tables.filter(visible);
  const rowsOf = table => [...table.rows].filter(visible);
  const label = row => shown(row.cells[0]).replace(/:$/, '').trim().toLowerCase();
  const headers = [];
  for (const table of visibleTables) {
    const rows = rowsOf(table);
    const start = rows.slice(0, 8).findIndex(row => row.cells.length >= 3
      && /^(?:student(?: name)?|name)?$/.test(label(row)) && /^c\s*\*$/i.test(shown(row.cells[1])));
    if (start >= 0) headers.push({ table, rows: rows.slice(start) });
  }
  if (!headers.length) return null;
  if (headers.length !== 1) return [{ ambiguous: true }];
  const { table, rows } = headers[0];
  const heads = [...rows[0].cells];
  const aligned = row => row.cells.length === heads.length
    && [...row.cells].every(cell => cell.colSpan === 1 && cell.rowSpan === 1);
  const details = rows.slice(1, 7);
  const points = details.find(row => label(row) === 'total points');
  const dates = details.find(row => label(row) === 'due date');
  const kinds = details.find(row => label(row) === 'category');
  if (!points || !dates || ![rows[0], points, dates, kinds].filter(Boolean).every(aligned)) return [];
  const categories = new Map([['homework', 'homework'], ['classwork', 'classwork'], ['tests', 'test'],
    ['test', 'test'], ['quizzes', 'quiz'], ['quiz', 'quiz'], ['exit ticket', 'exit_ticket']]);
  const columns = [];
  for (let index = 2; index < heads.length; index++) {
    if (!visible(heads[index])) continue;
    const title = shown(heads[index]);
    const max = shown(points.cells[index]);
    if (!title && !max) continue;
    const due = shown(dates.cells[index]);
    const date = dateOf(due);
    if (!title || title.length > 120 || !/^\d+(?:\.\d+)?$/.test(max)
      || !(Number(max) > 0 && Number(max) <= 1000) || (due && !date)) return [];
    const category = categories.get(shown(kinds?.cells[index]).toLowerCase());
    columns.push({ index, title, points: Number(max), date, ...(category ? { category } : {}) });
  }
  if (!columns.length) return [];
  const metadataEnd = Math.max(rows.indexOf(points), rows.indexOf(dates), rows.indexOf(kinds));
  let body = rows.slice(metadataEnd + 1).filter(row => !summary.test(label(row)));
  const split = !body.length;
  if (split) {
    /* The fixed headings and scrolling roster may be two sibling grids. */
    const next = visibleTables[visibleTables.indexOf(table) + 1];
    const region = 'main,section,article,form,[role="main"],[role="region"]';
    if (!next || next.closest(region) !== table.closest(region)) return [];
    let parent = table.parentElement;
    while (parent && !parent.contains(next)) parent = parent.parentElement;
    if (!parent) return [];
    const wrapper = grid => {
      while (grid.parentElement !== parent) grid = grid.parentElement;
      return grid;
    };
    if (wrapper(table).nextElementSibling !== wrapper(next)) return [];
    body = rowsOf(next).filter(row => !summary.test(label(row)));
    if (body.some(row => !shown(row.cells[0]).includes(','))) return [];
    if (visibleTables.slice(visibleTables.indexOf(next) + 1).some(other =>
      rowsOf(other).some(row => aligned(row) && shown(row.cells[0]).includes(',')))) return [{ ambiguous: true }];
  }
  /* Adjacent inline spans can yield "1191.67%" through innerText. Preserve the boundary. */
  function parts(el) {
    if (!visible(el) || el.matches('img,svg,i,[role=img],script,style')) return '';
    return text([...el.childNodes].map(node => node.nodeType === 3 ? node.nodeValue
      : node.nodeType === 1 ? parts(node) : '').join(' '));
  }
  let verifiedPair = false;
  function earned(cell, max) {
    if (!visible(cell) || [cell.dataset.status, cell.title, cell.getAttribute('aria-label')]
      .some(value => status.test(value || '') || /^(?:[MEHXIC]|hidden|not yet entered|incomplete|complete)$/i.test(value || ''))) return '';
    const value = parts(cell);
    if (!value || /^(?:[MEHXIC]|[-–—]|missing|excused|hidden|not yet entered|incomplete|complete)$/i.test(value)) return '';
    const pair = /^(\d+(?:\.\d+)?)\s+(\d+(?:\.(\d+))?)\s*%$/.exec(value);
    if (!pair) return /^\d+(?:\.\d+)?$/.test(value) && Number(value) <= 1000 && value.length <= 40 ? value : null;
    const tolerance = 0.5 * 10 ** -(pair[3]?.length || 0) + 1e-8;
    if (pair[1].length > 40 || Number(pair[1]) > 1000 || Math.abs(Number(pair[1]) * 100 / max - Number(pair[2])) > tolerance) return null;
    verifiedPair = true;
    return pair[1];
  }
  const people = [];
  for (const row of body) {
    if (!aligned(row)) return [];
    const name = shown(row.cells[0]);
    if (!name || !/\p{L}/u.test(name) || name.length > 120) return [];
    const scores = columns.map(({ index, points }) => earned(row.cells[index], points));
    if (scores.includes(null)) return [];
    people.push({ name, scores });
  }
  if (split && !verifiedPair) return [];
  const grid = report(columns, people);
  return grid ? [grid] : [];
}
