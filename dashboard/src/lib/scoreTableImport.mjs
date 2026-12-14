export const LULIA_ORIGIN = 'https://lulialessonlab.com';
export const SCORE_TABLE_PATH = '/grades/score-table';
export const READER_STORE_ID = 'mbhfognbencdgpilbniopckpbkcjpfeb';
export const READER_STORE_URL = 'https://chromewebstore.google.com/detail/lulia-reader/' + READER_STORE_ID;
export const SCORE_TABLE_CLAIM = 'claim-score-table';
export const SCORE_TABLE_LIMIT = 300;
export const TRANSFER_ID = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;

const validAction = (value) => value === undefined || ['import_scores', 'support', 'reteach'].includes(value);
const NUMBER = '\\d{1,6}(?:\\.\\d{1,6})?';
const SCORE = new RegExp('^(' + NUMBER + ')\\s*(?:(%)|(?:/|\\b(?:out of|of)\\s+)\\s*(' + NUMBER + '))?$', 'i');
const POINTS = /\s*(?:pts?|points?)\.?$/i;
const FIXED_SCORE = new RegExp('^' + NUMBER + '(?:%|/' + NUMBER + ')$');
const MAXIMUM = new RegExp('^' + NUMBER + '$');
const STATUS = /^(?:excused|exempt|excluded)$/i;
const normalized = (text) => text.trim().replace(/\s+/g, ' ');

export function mapScoreTable(selection) {
  const { title, mode, maximum, rows, partial, action } = selection ?? {};
  if (!validAction(action)) return { error: 'Choose a score report action.' };
  if (typeof title !== 'string' || !normalized(title) || normalized(title).length > 120) {
    return { error: 'Enter the assignment name (up to 120 characters).' };
  }
  if (mode !== 'points' && mode !== 'percent') return { error: 'Choose points or percentages.' };
  if (!Array.isArray(rows) || !rows.length || rows.length > SCORE_TABLE_LIMIT
    || !rows.every((row) => Array.isArray(row) && row.length === 2 && row.every((value) => typeof value === 'string'))) {
    return { error: 'Choose a table with up to 300 student rows.' };
  }
  const maxText = typeof maximum === 'string' ? maximum.trim() : '';
  const specified = mode === 'points' && maxText !== '' ? Number(maxText) : null;
  const scores = rows.map(([, raw]) => SCORE.exec(normalized(raw).replace(/^\+/, '').replace(POINTS, '')));
  const denominators = new Set(scores.flatMap((match) => match?.[3] ? [Number(match[3])] : []));
  if (scores.some((match, index) => match && (mode === 'points' ? match[2] : match[3] || POINTS.test(rows[index][1].trim())))) {
    return { error: 'The selected column mixes points and percentages. Choose a column with one score format.' };
  }
  if (mode === 'points' && ((specified !== null && !MAXIMUM.test(maxText)) || denominators.size > 1
    || (specified !== null && denominators.size && !denominators.has(specified)))) {
    return { error: 'Use scores with the same points possible, or import the site’s full report.' };
  }
  const points = specified ?? denominators.values().next().value;
  if (mode === 'points' && (!Number.isFinite(points) || points <= 0 || points > 1000)) {
    return { error: 'Enter the points possible for this assignment (greater than 0 and at most 1,000).' };
  }

  let skipped = 0;
  const mapped = rows.flatMap(([student, raw], index) => {
    const name = normalized(student);
    if (!name || name.length > 120 || !/\p{L}/u.test(name)) {
      skipped++;
      return [];
    }
    const score = normalized(raw);
    const match = scores[index];
    const value = match ? match[1] + (mode === 'percent' ? '%' : '/' + points)
      : STATUS.test(score) ? 'Excused' : score ? 'Unrecognized' : '';
    return [[name, value]];
  });
  if (!mapped.some(([, score]) => FIXED_SCORE.test(score))) {
    return { error: 'Choose a column with at least one numeric score.' };
  }
  return { report: { ...(action ? { action } : {}), title: normalized(title), rows: mapped, partial: partial === true, skipped } };
}

export function validScoreTable(report) {
  return validAction(report?.action) && typeof report?.title === 'string' && report.title.trim().length > 0 && report.title.length <= 120
    && typeof report.partial === 'boolean' && Number.isSafeInteger(report.skipped) && report.skipped >= 0
    && Array.isArray(report.rows) && report.rows.length > 0 && report.rows.length + report.skipped <= SCORE_TABLE_LIMIT
    && report.rows.every((row) => Array.isArray(row) && row.length === 2
      && typeof row[0] === 'string' && row[0].trim().length > 0 && row[0].length <= 120
      && typeof row[1] === 'string' && (['', 'Excused', 'Unrecognized'].includes(row[1]) || FIXED_SCORE.test(row[1])));
}

export function reviewCsv(report) {
  const quote = (cell) => '"' + cell.replaceAll('"', '""') + '"';
  return [['Student Name', 'Score'], ...report.rows].map((row) => row.map(quote).join(',')).join('\r\n');
}

export function takeScoreTable(transfers, id, sender, now) {
  if (typeof id !== 'string' || !TRANSFER_ID.test(id) || sender?.origin !== LULIA_ORIGIN || sender.frameId !== 0) return null;
  let url;
  try { url = new URL(sender.url); } catch { return null; }
  if (url.origin !== LULIA_ORIGIN || url.pathname !== SCORE_TABLE_PATH
    || url.search || (url.hash && url.hash !== '#' + id)) return null;
  const pending = transfers.get(id);
  if (!pending || pending.tabId !== sender.tab?.id) return null;
  transfers.delete(id);
  return pending.expires > now ? pending.report : null;
}
