import { addDays, iso, mondayOf, planningDay } from './schoolWeek.mjs';
import { extras, lessonCore, supportProfiles } from './lessonCollection.mjs';

export const packageFormats = [...lessonCore, ...extras.map(([id]) => id)];
const weekdays = ['mon', 'tue', 'wed', 'thu', 'fri'];
const numbers = ['zero','one','two','three','four','five','six','seven','eight','nine','ten','eleven','twelve'];
// Only normalize the matching copy. Preserve the teacher's spelling and line breaks in the plan note.
function requestWords(input) {
  return input.normalize('NFKC').replace(/[\u2010-\u2015\u2212]/g, '-').replace(/[^\S\n]+/g, ' ').trim();
}

function duration(text) {
  const match = /\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)[\s-]+(?:(?:school|teaching|instructional)[\s-]+)?(day|week)s?\b/i.exec(text);
  if (!match) return null;
  const n = /^\d+$/.test(match[1]) ? Number(match[1]) : numbers.indexOf(match[1].toLowerCase());
  return match[2].toLowerCase() === 'week' ? 5*n : n;
}

export function detectPackage(input) {
  const text = requestWords(input).replace(/\s+/g, ' ').toLowerCase();
  // Match the requested resource, without limiting the length of the grade or course name.
  // A unit test, a unit price and a worksheet *for* a unit are not requests to build a unit.
  const target = /\b(?:unit(?![ -]+(?:rates?|tests?|prices?|costs?|circle|conversions?|fractions?|of measure(?:ment)?|quizzes|quiz|assessments?)\b)|lessons?|(?:instructional|teaching) (?:package|pack|bundle|collection))\b/.exec(text);
  if (!target) return null;
  const before = text.slice(0, target.index);
  const after = text.slice(target.index + target[0].length);
  if (/\b(?:worksheets?|quiz(?:zes)?|tests?|assessments?|slides?|exit tickets?|warm[ -]?ups?|homework|rubrics?|task cards?|study guides?|do not|don['’]t|without|instead of)\b/.test(before)) return null;
  const full = /\b(?:complete|full|whole|entire|thematic|instructional|multi[ -]?day|week[ -]?long)\b/.test(before);
  const span = duration(before);
  if (target[0] === 'unit') {
    return full || span || /^ (?:on|for|about|covering)\b/.test(after) ? 'unit' : null;
  }
  const collection = /^ (?:package|pack|bundle|collection)\b/.test(after) || !target[0].startsWith('lesson');
  const materials = /\bslides\b/.test(text) && /\b(worksheet|exit ticket|quiz|guided notes|task cards)s?\b/.test(text);
  const week = /\bweek(?:[ -]?long| of)\b/.test(before);
  const multiDay = span > 1 || week || /\bmulti[ -]?day\b/.test(before);
  if (collection || materials || ((full || multiDay) && !/^ plans?\b/.test(after))) {
    return multiDay || duration(text) > 1 ? 'unit' : 'lesson';
  }
  return null;
}

const assessmentDay = /\b(monday|tuesday|wednesday|thursday|friday)(?:['’]s)?\s+(?=(?:quiz(?:zes)?|tests?|assessments?)\b)/i;
const optOut = {
  homework_packet:'homework', quiz_test:'quiz(?:zes)?|test|assessment', slide_deck:'teaching slides|slides',
  student_slides:'student slides|slides', warm_up:'warm[ -]?up', worksheet:'worksheet',
  exit_ticket:'exit ticket', study_guide:'study guide', teacher_guide:'teacher guide',
  key_terms:'guided notes', task_cards:'task cards', vocab_cards:'vocabulary cards',
};

// Keep the scope of a negative list local. A subsequent positive "with" starts a new request.
function omissions(text) {
  const parts = [];
  const positive = text.replace(/\b(?:no|without|omit|exclude|skip|do not include|don['’]t include)\s+(.+?)(?=[.!?;\n]|\b(?:but|with|include|add|instead|plus)\b|$)/gi,
    (_, list) => {
      parts.push(...list.split(/,|\b(?:and|or|nor)\b/i).map(part =>
        part.trim().replace(/^(?:(?:a|any|the|no|an|optional|extra)\s+)+/i,'').replace(assessmentDay,'')));
      return ' ';
    });
  return {positive, excludes:pattern => parts.some(part => new RegExp('^(?:' + pattern + ')s?\\b','i').test(part))};
}

function inferredProfiles(text) {
  const choices = [];
  if (/\b(?:beginning english|beginner ells?|ell beginners?|newcomers?)\b/i.test(text)) choices.push('ell_beginner');
  if (/\b(?:intermediate english|intermediate ells?|ell intermediate)\b/i.test(text)) choices.push('ell_intermediate');
  if (/\b(?:gifted|enrichment copy)\b/i.test(text)) choices.push('gifted_enriched');
  if (/\breduced reading\b/i.test(text)) choices.push('iep_reading_reduced');
  if (/\b504 extended time\b/i.test(text)) choices.push('504_extended_time');
  return choices;
}

export function packageDraft(text, overrides = {}, now = new Date()) {
  const mode = overrides.mode ?? detectPackage(text);
  if (!mode || mode === 'off') return null;
  const words = requestWords(text);
  const days = mode === 'lesson' ? 1 : (overrides.days ?? duration(words) ?? 5);
  const {positive, excludes} = omissions(words);
  const formats = overrides.formats ?? packageFormats.filter(id => !excludes(optOut[id]));
  const hasSheet = formats.includes('worksheet');
  const profiles = hasSheet ? overrides.profiles ?? inferredProfiles(positive) : [];
  const weekday = assessmentDay.exec(positive) ||
    /\b(?:quiz|test|assessment) (?:on )?(monday|tuesday|wednesday|thursday|friday)\b/i.exec(positive);
  const askedDay = weekday?.[1].toLowerCase().slice(0,3);
  const quizDay = formats.includes('quiz_test') && !(mode === 'lesson' && overrides.date)
    ? overrides.quizDay ?? askedDay ?? null : null;
  const look = /\b(?:ink[- ]?saver|black[ -]and[ -]white|grayscale)\b/i.test(words) ? 'ink_saver'
    : /\bacademic (?:look|style)\b/i.test(words) ? 'academic'
    : /\bworkbook\b/i.test(words) ? 'workbook'
    : /\billustrated\b/i.test(words) ? 'illustrated' : '';
  const printLook = overrides.printLook ?? look;
  const illustrated = hasSheet && (overrides.illustrated ?? !excludes('illustration|picture|image|drawing'));
  const suggestSupport = /\b(?:differentiat\w*|accommodat\w*|multilingual|iep|504|esl|ells?|learners|support copies)\b/i.test(positive);
  let start = planningDay(now);
  if (/\bnext week\b/i.test(words) || start.getDay() + days > 6) start = addDays(mondayOf(now),7);
  if (quizDay && days >= 1 && days <= 5) {
    const slot = weekdays.indexOf(quizDay);
    if (start.getDay() - 1 > slot) start = addDays(mondayOf(start),7);
    if (start.getDay() - 1 + days <= slot) start = addDays(mondayOf(start),slot + 1 - days);
  }
  const date = overrides.date ?? iso(start);
  start = new Date(date + 'T12:00:00');
  let issue = '';
  if (text.trim().length > 600) issue = 'Keep the request to 600 characters or fewer.';
  else if (mode === 'unit' && (days < 2 || days > 5)) issue = 'Choose two to five days. Plan longer units one week at a time.';
  else if (!date || iso(start) !== date || !start.getDay() || start.getDay()+days > 6) issue = 'Choose dates that fit Monday through Friday in one school week.';
  else if (quizDay && !weekdays.slice(start.getDay()-1,start.getDay()-1+days).includes(quizDay)) issue = 'Choose a quiz day within these dates.';
  else if (!formats.length) issue = 'Choose at least one material.';
  else if (days > 1 && !formats.some(id => ['warm_up','teacher_guide','worksheet','student_slides','exit_ticket','slide_deck'].includes(id))) issue = 'Choose a daily material for this unit.';
  return { mode, days, date, formats, quizDay, illustrated, profiles, printLook, suggestSupport, issue };
}

export function previewRequest(classId, text, draft) {
  if (draft.issue) throw new Error(draft.issue);
  const start = new Date(draft.date + 'T12:00:00');
  return {
    class_id: classId, week_start: iso(mondayOf(start)), days: draft.days,
    expected_dates: Array.from({length:draft.days}, (_,i) => iso(addDays(start,i))),
    note: text.trim(), ...(draft.printLook && {print_look:draft.printLook}),
    package_request: {mode:draft.mode, formats:draft.formats, quiz_day:draft.quizDay || null,
      illustrated:draft.illustrated, profiles:draft.profiles},
  };
}

export function packageDefaults(preview) {
  const shape = preview.day_shape || preview.plan_data?.day_shape;
  const settings = shape?.package_request;
  const images = [], copies = {};
  if (settings) {
    const profiles = (settings.profiles || []).filter(id => Object.hasOwn(supportProfiles,id));
    for (const item of preview.daily_plans || preview.plan_data?.daily_plans || []) {
      if (!item.work_orders?.some(order => order.output_template_id === 'worksheet')) continue;
      if (settings.illustrated) images.push(item.day);
      if (profiles.length) copies[item.day + '/worksheet'] = [...profiles];
    }
  }
  return { images, copies };
}

// Preserve the requested formats on a new schedule, independent of the Week Plan defaults.
export function reschedulePackage(settings, dates) {
  const mode = dates.length === 1 ? 'lesson' : 'unit';
  const slots = dates.map(value => weekdays[new Date(value + 'T12:00:00').getDay()-1]);
  if (!slots.length || slots.includes(undefined) || (settings.quiz_day && !slots.includes(settings.quiz_day))) {
    throw new Error('Include the requested quiz day, or choose new dates in Create.');
  }
  return { package_request:{...settings, mode}, days:dates.length, expected_dates:dates };
}
