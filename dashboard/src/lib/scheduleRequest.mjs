import { daysFrom, weekDates } from './startOver.mjs';

const weekdays = ['mon', 'tue', 'wed', 'thu', 'fri'];
const numbers = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven'];
const day = '(?:mon(?:day)?|tue(?:s|sday)?|wed(?:s|nesday)?|thu(?:r|rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|\\d{4}-\\d{2}-\\d{2})';
const number = '(\\d+|' + numbers.join('|') + ')';
const count = number + '\\s+(?:teaching\\s+|school\\s+)?days?';
const start = '(?:(?:start|begin)(?: (?:the|this|my) (?:week|plan|schedule|preview))?(?: on| from)?'
  + '|(?:move|change|set) (?:the |this |my )?(?:start(?: date)?|first day|week) to) ';
const limit = '(?:only )?(?:plan|teach|do|use|make it|set (?:the week|it) to) (?:only )?';
const startRequest = new RegExp('^' + start + '(' + day + ')(?:(?: for | and (?:' + limit + ')?)' + count + ')?$');
const countRequest = new RegExp('^' + limit + count + '$');
const weekLength = new RegExp('^make (?:this|it|the week) (?:a )?' + number + '-day week$');
const rangeRequest = new RegExp('^' + limit + '(?:from )?(' + day + ') (?:to|through|thru|until) (' + day + ')$');
const dayList = new RegExp('^' + limit + day + '(?:, | and )' + day + '\\b');

const unclearStart = new RegExp('^' + start + '(?:next |this )?' + day + '(?:$| (?:and|for)\\b)');
const scheduleIntent = /\b(?:schedule the week|(?:change|adjust|shift|move|fix|update|redo|set) (?:the |this |my )?(?:schedule|dates|first day|start date|teaching days|school days))\b/;
const dayChange = new RegExp('^(?:skip|drop|remove|add) (?:a |one )?(?:teaching day|school day|' + day
  + ')(?:$| (?:because|due to|altogether|entirely)\\b|(?: and |, )' + day + '\\b)');
const closure = new RegExp('\\bno school (?:on )?' + day + '\\b');
const moveLesson = new RegExp('\\b(?:move|swap|reschedule|shift|push|postpone) (?:the |this )?(?:(?:' + day
  + ")(?:'s)? (?:lesson|class)|lesson|class|" + day + ')(?:$| (?:to|with|and|until)\\b)');

function asDate(value, week) {
  return /^\d/.test(value) ? value : week[weekdays.indexOf(value.slice(0, 3))];
}

/** The preview API counts positions from Monday. Its calendar filter skips closures inside that span. */
export function previewDayLimit(weekDate, dates) {
  return weekDates(weekDate).indexOf(dates.at(-1)) + 1;
}

/** Resolve standalone schedule requests within the week on screen. Other edits still go to lesson revision. */
export function scheduleRequest(message, { weekDate, firstDay, teachingDays, dates }) {
  const text = message.trim().toLowerCase().replace(/’/g, "'").replace(/,\s*(?=and\b)/g, ' ').replace(/\s+/g, ' ')
    .replace(/^(?:(?:please|(?:can|could|would) (?:you|we)) )+/, '')
    .replace(/[.!?]+$/, '').replace(/,? please$/, '');
  const starts = text.match(startRequest);
  const counts = text.match(countRequest) || text.match(weekLength);
  const range = text.match(rangeRequest);

  if (!starts && !counts && !range) {
    const unclear = unclearStart.test(text) || scheduleIntent.test(text) || dayChange.test(text)
      || moveLesson.test(text) || dayList.test(text) || closure.test(text);
    return unclear ? { reason: 'unsupported' } : null;
  }

  const week = weekDates(weekDate);
  const firstWord = starts?.[1] || range?.[1];
  const requestedDay = firstWord ? asDate(firstWord, week) : firstDay;
  const last = range ? asDate(range[2], week) : week.at(-1);
  if (!week.includes(requestedDay) || !week.includes(last)) return { reason: 'outside' };
  if (!dates.includes(requestedDay) || (range && !dates.includes(last))) return { reason: 'closed' };
  if (requestedDay > last) return { reason: 'unsupported' };

  const countWord = starts?.[2] || counts?.[1];
  const available = dates.filter(date => date >= requestedDay && date <= last).length;
  const requestedCount = countWord
    ? (numbers.includes(countWord) ? numbers.indexOf(countWord) : Number(countWord))
    : range ? available : Math.min(teachingDays, available);
  if (requestedCount < 1 || requestedCount > available) return { reason: 'too-many' };
  const proposal = daysFrom(dates, requestedDay, requestedCount);
  return { firstDay: requestedDay, teachingDays: proposal.count, dates: proposal.days };
}
