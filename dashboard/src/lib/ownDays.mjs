// A class's own days (Phase 169): days the teacher keeps for their own plans, where Lulia plans no lesson or sheet.
// This reads a plain request to keep days of the week on screen, with no model; anything less plain goes to Lulia,
// which may answer with the days too. Nothing is kept until the teacher presses Keep.
import { weekDates } from './startOver.mjs';

const WEEKDAYS = ['mon', 'tue', 'wed', 'thu', 'fri'];
const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];

const dayWord = '(?:mon(?:day)?|tue(?:s|sday)?|wed(?:s|nesday)?|thu(?:r|rs|rsday)?|fri(?:day)?)';
const monthWord = '(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)';
const dateWord = '(?:\\d{4}-\\d{2}-\\d{2}|\\d{1,2}[-/]\\d{1,2}|' + monthWord + '\\.? \\d{1,2}(?:st|nd|rd|th)?)';
const one = '(?:(?:this |next |on )?' + dayWord + '(?:,? (?:the )?' + dateWord + ')?|(?:the )?' + dateWord + ')';
const list = '(' + one + '(?:(?:,? and |, | & )' + one + ')*)';
// What ends the days: the end, a stop, or a word that starts another part of the sentence ("Thursday's" does not).
const after = '(?=$|[.,;:!?]| (?:and|because|so|since|while|when|i|i\'ll|we|for|as|too|please)\\b)';

const ASKS = [
  new RegExp('\\b(?:leave|keep|make|have)\\s+' + list + '\\s+(?:blank|empty|open|free|clear|unplanned)\\b'),
  new RegExp('\\b(?:leave|keep|save|hold|block(?: off| out)?)\\s+' + list + '\\s+(?:for me|for myself|to me|as mine|for my own\\b|as my own\\b|mine\\b)'),
  new RegExp('\\b(?:no|without) (?:lulia )?(?:lessons?|plans?|sheets?|materials?)(?: planned| from lulia)? (?:on|for) ' + list + after),
  new RegExp('\\b(?:plan )?nothing (?:on|for) ' + list + after),
  new RegExp('\\b(?:skip|drop)\\s+' + list + after),
  new RegExp('\\bmy own (?:project|thing|lessons?|plans?|activit(?:y|ies)|unit|stuff)\\b[^.!?]{0,30}?\\b(?:on|for) ' + list + after),
];
// Words that ask Lulia for some other change, so the rest of the message still needs sending.
const OTHER_CHANGE = /\b(?:make(?! sure)|add|change|replace|swap|turn|use|instead|harder|easier|more|less|fewer|put|write|move)\b/;

function normal(message) {
  return message.trim().toLowerCase().replace(/[’‘]/g, "'").replace(/\s+/g, ' ');
}

/** The date a word names, near the week on screen. Null when it names none. */
export function dateOf(word, weekDate) {
  const text = word.trim().toLowerCase().replace(/^(?:this|next|on|the) /, '').replace(/^(?:this|next|on|the) /, '');
  const week = weekDates(weekDate);
  const day = text.match(new RegExp('^(' + dayWord + ')(?:,? (?:the )?(.+))?$'));
  if (day && !day[2]) return week[WEEKDAYS.indexOf(day[1].slice(0, 3))];
  const datePart = day ? day[2] : text;
  if (/^\d{4}-\d{2}-\d{2}$/.test(datePart)) return datePart;
  let month; let dayNumber;
  const numeric = datePart.match(/^(\d{1,2})[-/](\d{1,2})$/);
  const named = datePart.match(/^([a-z]+)\.? (\d{1,2})(?:st|nd|rd|th)?$/);
  if (numeric) { month = Number(numeric[1]); dayNumber = Number(numeric[2]); }
  else if (named) { month = MONTHS.indexOf(named[1].slice(0, 3)) + 1; dayNumber = Number(named[2]); }
  if (!month || month > 12 || !dayNumber || dayNumber > 31) return null;
  // The year that puts the date nearest the week on screen, so December and January both work.
  const base = new Date(`${weekDate}T12:00:00`);
  const candidates = [-1, 0, 1].map(shift => new Date(base.getFullYear() + shift, month - 1, dayNumber, 12));
  const best = candidates.filter(d => d.getMonth() === month - 1)
    .sort((a, b) => Math.abs(a - base) - Math.abs(b - base))[0];
  if (!best) return null;
  const pad = n => String(n).padStart(2, '0');
  return `${best.getFullYear()}-${pad(best.getMonth() + 1)}-${pad(best.getDate())}`;
}

function wordsOf(found) {
  return found.split(/,? and |, | & /).map(word => word.trim()).filter(Boolean);
}

/**
 * A plain request to keep days of the week on screen for the teacher's own plans.
 * {dates, rest} with the dates in order (``rest``: the message asks for something else too); {reason} when it names
 * a day that is not a teaching day of this preview; null when it is not such a request.
 */
export function ownDaysRequest(message, { weekDate, dates }) {
  const text = normal(message);
  let match = null;
  for (const ask of ASKS) {
    match = text.match(ask);
    if (match) break;
  }
  if (!match) return null;
  const named = wordsOf(match[1]).map(word => dateOf(word, weekDate));
  if (!named.length || named.some(day => !day)) return null;
  if (named.some(day => !weekDates(weekDate).includes(day))) return { reason: 'outside' };
  if (named.some(day => !dates.includes(day))) return { reason: 'closed' };
  const rest = text.replace(match[0], ' ');
  return { dates: [...new Set(named)].sort(), rest: OTHER_CHANGE.test(rest) };
}

export function dayName(isoDate) {
  const d = new Date(`${isoDate}T12:00:00`);
  return `${DAY_NAMES[(d.getDay() + 6) % 7]}, ${d.toLocaleDateString('en-US', { month: 'short' })} ${d.getDate()}`;
}

export function namesText(dates) {
  const said = [...dates].sort().map(dayName);
  return said.length < 2 ? (said[0] || '') : `${said.slice(0, -1).join(', ')} and ${said.at(-1)}`;
}

/** The question before anything is kept. */
export function keepQuestion(dates) {
  return `Keep ${namesText(dates)} as your own?`;
}

export function keepEffect(dates) {
  const them = dates.length === 1 ? 'it' : 'them';
  return `Lulia will plan no lesson or sheet on ${them} for this class, here, on the Calendar and in the year, `
    + `and the lessons planned for ${them} move to the next school days.`;
}

/** What the preview is built from once the days are kept: its other days. */
export function remainingDates(previousDates, own) {
  return previousDates.filter(day => !own.includes(day));
}
