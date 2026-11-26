export const supportedReports = {
  ixl: {
    name: 'IXL',
    reports: [
      ['score-grid', 'Score Grid', /^score grid$/i, 'smartscore'],
      ['student-score-chart', 'Student Score Chart', /^student score chart$/i, 'smartscore'],
      ['skill-score-chart', 'Skill Score Chart', /^skill score chart$/i, 'smartscore'],
      ['trouble-spots', 'Trouble Spots', /^trouble spots$/i, 'aggregate'],
    ],
  },
  quill: {
    name: 'Quill',
    reports: [
      ['class-summary', 'Class Summary', /^class summary$/i, 'aggregate'],
      ['student-results', 'Student Results', /^student results$/i, 'proficiency'],
      ['activity-analysis', 'Activity Analysis', /^activity analysis$/i, 'score'],
    ],
  },
  brainpop: {
    name: 'BrainPOP',
    reports: [
      ['assignment-report', 'Assignment Report', /^(assignment report|assignment results|assignment progress)$/i, 'score'],
      ['activity-progress', 'Activity Progress', /^activity progress$/i, 'score'],
    ],
  },
};

export const catalog = {
  'comparing-fractions': ['Comparing fractions', /^compar(?:e|ing) fractions$/i, 'Compare two fractions on a number line and explain which is greater.'],
  'fraction-operations': ['Fraction operations', /^(fraction operations|(?:add|subtract|multiply|divide)(?:ing)? fractions|fractions)$/i, 'Model the operation with fraction diagrams.'],
  'unit-rates': ['Unit rates', /^(unit rates?|find unit rates?|ratios? and unit rates?)$/i, 'Compare two real-world rates with a double number line.'],
  ratios: ['Ratios', /^(ratios?|equivalent ratios?)$/i, 'Use a ratio table to compare two quantities.'],
  'place-value': ['Place value', /^place value$/i, 'Use a place-value chart to explain how the digits change.'],
  'linear-functions': ['Linear functions', /^linear functions?$/i, 'Connect a table, graph, and equation for the same relationship.'],
  'coordinate-plane': ['Coordinate plane', /^(coordinate plane|graph points)$/i, 'Plot and explain points on a coordinate grid.'],
  multiplication: ['Multiplication', /^multiplication$/i, 'Represent a multiplication problem with an array.'],
  division: ['Division', /^division$/i, 'Draw equal groups to explain a division result.'],
  'sentence-combining': ['Sentence combining', /^(sentence combining|combine sentences)$/i, 'Combine two sentences and compare the meaning of both versions.'],
  'verb-tense': ['Verb tense', /^(verb tense|verb tenses|consistent verb tense)$/i, 'Revise a short passage for consistent verb tense.'],
  'subject-verb-agreement': ['Subject–verb agreement', /^subject[ –-]verb agreement$/i, 'Underline the subject and choose the verb that agrees with it.'],
  'sentence-fragments': ['Sentence fragments', /^(sentence )?fragments?$/i, 'Turn a fragment into a complete sentence with a subject and verb.'],
  'run-on-sentences': ['Run-on sentences', /^run[ -]on sentences?$/i, 'Find the boundary between two ideas and revise the run-on.'],
  capitalization: ['Capitalization', /^capitalization$/i, 'Correct capitalization in a short paragraph and explain each change.'],
  punctuation: ['Punctuation', /^(punctuation|commas)$/i, 'Choose punctuation for three sentences and explain the difference.'],
  transitions: ['Transitions', /^transitions?$/i, 'Choose transition words that clarify the relationship between ideas.'],
  'text-evidence': ['Text evidence', /^(text evidence|textual evidence|using evidence)$/i, 'Choose a detail from a short passage and explain what it supports.'],
  'rock-cycle': ['Rock cycle', /^(the )?rock cycle$/i, 'Trace how a rock changes from one type to another.'],
  'water-cycle': ['Water cycle', /^(the )?water cycle$/i, 'Explain how water moves between two stages of the cycle.'],
  ecosystems: ['Ecosystems', /^ecosystems?$/i, 'Trace one interaction through a food web.'],
  photosynthesis: ['Photosynthesis', /^photosynthesis$/i, 'Use a diagram to explain inputs and outputs of photosynthesis.'],
};

const proficiency = {
  'no proficiency': 'No proficiency',
  'partial proficiency': 'Partial proficiency',
  'full proficiency': 'Full proficiency',
  'gained some proficiency': 'Gained Some Proficiency',
  'gained full proficiency': 'Gained Full Proficiency',
  'maintained proficiency': 'Maintained Proficiency',
};

const NAME_HEADER = /^(students?|student name|names?|learners?)$/i;
const TOTAL_HEADER = /^(points possible|max(?:imum)? points|out of|total points)$/i;
const NON_SCORE_HEADER = /^(time(?: spent)?|questions?(?: count| answered)?|skills? practiced|activity|activities|activity status|class average|status|completion|completed|progress|average time)$/i;
const SCORE_HEADER = /^(scores?|score \(%\)|percentage|percent(?:age)? score|points earned|smartscore|proficiency|correct|result|results)$/i;
const SMARTSCORE_HEADER = /^smart\s*score(?:\s*\(0[ –-]100\))?$/i;
const IXL_SKILL_HEADER = /^[A-Z]{1,3}\.\d{1,3}(?:\s+\S.{0,196})?$/iu;
const AGGREGATE_HEADER = /^(skills?|writing skills?|topics?|trouble spots?)$/i;
const QUIZ_HEADER = /^(overall score|quiz(?: score)?|quiz score \(%\))$/i;
const AGGREGATE_METRIC = /^(?:(?:students?|learners?)\s+)?(?:below (?:target|proficiency)|need(?:s|ing)? (?:help|practice)|struggling|not yet proficient)$/i;
const STUDENT_LABEL = /^[\p{L}][\p{L}\p{M}.'’,-]+(?:\s+[\p{L}][\p{L}\p{M}.'’,-]+)+$/u;
const SUMMARY_LABEL = /^(?:(?:(?:class|group|subgroup|section|cohort|school|district|team)(?:\s+[\p{L}\d-]+){0,3}|grand|overall|student)\s+)?(?:sub[- ]?totals?|totals?|averages?|avg\.?|means?|medians?|summar(?:y|ies))(?:\s+(?:scores?|results?|for (?:the )?(?:class|group|subgroup|section)))?(?:\s*\([^)]*\))?$/iu;
const FOOTER_LABEL = /^(?:all (?:students|learners)|entire class|previous|next|results|rows|page|rows per page|(?:page|rows?|results?)\s+\d+(?:\s*(?:of|[-–/])\s*\d+){0,2})$/i;
const isReportSummary = (label) => SUMMARY_LABEL.test(label) || FOOTER_LABEL.test(label);
const confident = (token) => Number.isFinite(token.confidence) && token.confidence >= 80;
const clean = (value) => String(value ?? '').replace(/\s+/g, ' ').trim();
const normalized = (value) => clean(value).toLowerCase();
const skillFor = (value) => Object.keys(catalog).find((key) => catalog[key][1].test(clean(value).replace(/^[A-Z]{1,3}\.\d{1,3}\s+/i, ''))) ?? '';

export function captureSurfaceAllowed(surface) {
  return surface === 'browser' || surface === 'window';
}

function linesFrom(tokens) {
  const lines = [];
  const byHeight = tokens.filter((token) => clean(token.text) && Number.isFinite(token.x) && Number.isFinite(token.y))
    .sort((a, b) => (a.y + a.height / 2) - (b.y + b.height / 2));
  for (const token of byHeight) {
    const center = token.y + token.height / 2;
    const line = lines.at(-1);
    if (line && Math.abs(line.center - center) <= Math.max(5, Math.min(token.height, line.height) * 0.48)) {
      line.tokens.push(token);
    } else {
      lines.push({ center, height: token.height, tokens: [token] });
    }
  }
  return lines.map((line) => {
    const items = line.tokens.sort((a, b) => a.x - b.x);
    return { ...line, tokens: items, text: clean(items.map((token) => token.text).join(' ')) };
  });
}

function headerGroups(tokens) {
  const groups = [];
  for (const token of tokens) {
    const group = groups.at(-1);
    const right = token.x + token.width;
    if (group && token.x - group.right <= Math.max(13, token.height * 1.1)) {
      group.text += ' ' + clean(token.text);
      group.right = Math.max(group.right, right);
      group.trusted &&= confident(token);
    } else {
      groups.push({ text: clean(token.text), x: token.x, right, trusted: confident(token) });
    }
  }
  return groups;
}

function valuesFor(tokens, columns) {
  return columns.map((col, index) => {
    const right = columns[index + 1]?.x ?? Infinity;
    const left = index === 0 ? col.x - 40 : col.x - 21;
    const bits = tokens.filter((token) => token.x >= left && token.x < right - 21);
    return {
      text: clean(bits.map((token) => token.text).join(' ')),
      confidentlyRead: bits.length > 0 && bits.every((token) => token.confidence >= 80),
    };
  });
}

function stripProvider(text, providerName) {
  const prefix = providerName.toLowerCase() + ' ';
  return text.toLowerCase().startsWith(prefix) ? text.slice(prefix.length) : text;
}

function recognize(provider, lines) {
  const config = supportedReports[provider];
  if (!config) return null;
  let match = null;
  for (const [index, line] of lines.slice(0, 8).entries()) {
    if (line.center - lines[0].center > line.height * 12) break;
    const groups = headerGroups(line.tokens);
    const first = groups[0];
    if (groups.length > 1 && (NAME_HEADER.test(first.text) || AGGREGATE_HEADER.test(first.text))) break;
    if (!first.trusted) continue;
    const title = stripProvider(first.text, config.name);
    const report = config.reports.find((item) => item[2].test(title));
    if (report) {
      if (match) return null;
      match = { provider, kind: report[0], name: report[1], format: report[3], source: config.name, titleIndex: index };
    }
  }
  return match;
}

export function detectReport(provider, tokens) {
  return readReportFrame(provider, tokens)?.context ?? null;
}

function prefixedLine(lines, pattern) {
  const matches = lines.filter((line) => pattern.test(line.text));
  if (!matches.length || matches.some((line) => !line.tokens.every(confident))) return '';
  const values = new Set(matches.map((line) => line.text.match(pattern)[1]));
  return values.size === 1 ? [...values][0] : '';
}

function contextFor(report, top, columns) {
  const fields = top.flatMap((line) => {
    const match = line.text.match(/^(topic|skill|quiz|assignment|activity|class|grade|subject|group|section|student|date range|dates?|period|filter)\s*[:–-]\s*(.*)$/i);
    if (!match) return [];
    const label = match[1][0].toUpperCase() + match[1].slice(1).toLowerCase();
    const value = match[2].trim();
    return [{ label, value, trusted: Boolean(value) && value.length <= 160 && line.tokens.every(confident) }];
  });
  const identityLabels = fields.filter((entry) => entry.trusted).map(({ label, value }) => ({ label, value }));
  const uncertainLabels = fields.filter((entry) => !entry.trusted).map((entry) => entry.label).sort();
  function firstField(...labels) {
    for (const label of labels) {
      const matching = fields.filter((entry) => entry.label === label);
      if (!matching.length) continue;
      return matching.every((entry) => entry.trusted && entry.value === matching[0].value) ? matching[0].value : '';
    }
    return '';
  }
  const observedTopic = firstField('Skill', 'Topic', 'Quiz');
  const skillLine = report.kind === 'skill-score-chart' && top.find((line) => line.tokens.every(confident) && (skillFor(line.text) || IXL_SKILL_HEADER.test(line.text)));
  const sourceHeading = observedTopic || skillLine?.text || '';
  const title = sourceHeading || firstField('Assignment', 'Activity');
  const classLabel = firstField('Class');
  const period = firstField('Date range', 'Date', 'Dates', 'Period');
  const selectedStudent = firstField('Student');
  const studentLabel = STUDENT_LABEL.test(selectedStudent) && !isReportSummary(selectedStudent) ? selectedStudent : '';
  const totalText = prefixedLine(top, /^(?:students|class size)\s*[:–-]\s*(\d{1,3})$/i);
  const assessed = prefixedLine(top, /^(?:students (?:assessed|observed)|assessed students)\s*[:–-]\s*(\d{1,3})$/i);
  return {
    ...report, title, classLabel, period, identityLabels, uncertainLabels,
    studentLabel, classTotal: totalText ? Number(totalText) : null,
    observedTotal: assessed ? Number(assessed) : null,
    sourceHeading,
    columnKey: JSON.stringify(columns.map((column) => normalized(column.text))),
  };
}

function setContextKey(context) {
  const identity = context.identityLabels.map(({ label, value }) => label + ': ' + normalized(value)).sort();
  return { ...context, key: JSON.stringify([
    context.provider, context.kind, normalized(context.title), identity, context.uncertainLabels,
    context.classTotal, context.observedTotal, context.columnKey,
  ]) };
}

function numberFor(text) {
  return /^\d{1,4}(?:\.\d{1,2})?$/.test(clean(text)) ? Number(text) : null;
}

function readCell(cell, context, heading, possible) {
  const type = context.format;
  const genericHeading = SCORE_HEADER.test(heading) || SMARTSCORE_HEADER.test(heading) || QUIZ_HEADER.test(heading);
  const sourceHeading = genericHeading ? context.sourceHeading : heading;
  const skill = skillFor(sourceHeading);
  const raw = cell.text;
  const base = { skill, sourceHeading, heading, type, value: null, maximum: null, status: 'pending' };
  if (!cell.confidentlyRead) return base;
  if (type === 'proficiency') {
    const value = proficiency[normalized(raw)];
    return value ? { ...base, value, status: 'observed' } : base;
  }
  if (type === 'smartscore') {
    const value = /^\d{1,3}$/.test(raw) ? Number(raw) : null;
    return value != null && value <= 100 ? { ...base, value, maximum: 100, status: 'observed' } : base;
  }
  const split = raw.match(/^(\d{1,4}(?:\.\d{1,2})?)\s*(?:\/|of)\s*(\d{1,4}(?:\.\d{1,2})?)$/i);
  const percent = /^\d{1,3}(?:\.\d{1,2})?\s*%$/.test(raw);
  const possiblePoints = possible?.confidentlyRead ? numberFor(possible.text) : null;
  if (split && (/%|percent/i.test(heading) || (possiblePoints != null && possiblePoints !== Number(split[2])))) return base;
  const value = split ? Number(split[1]) : numberFor(percent ? raw.replace(/%$/, '').trim() : raw);
  const maximum = split ? Number(split[2]) : percent || /%|percent/i.test(heading)
    ? 100
    : possiblePoints;
  if (value == null || maximum == null || maximum <= 0 || value > maximum) return base;
  return { ...base, value, maximum, type: type === 'score' && (percent || /%|percent/i.test(heading)) ? 'percent' : type, status: 'observed' };
}

function scoreColumn(header, format) {
  if (TOTAL_HEADER.test(header) || NON_SCORE_HEADER.test(header)) return false;
  if (format === 'smartscore') return SMARTSCORE_HEADER.test(header) || Boolean(skillFor(header)) || IXL_SKILL_HEADER.test(header);
  return format === 'proficiency' || SCORE_HEADER.test(header) || Boolean(skillFor(header));
}

function learnerAggregate(sourceHeading, below, observed, { observedTotal, classTotal }) {
  if (!Number.isInteger(below) || !Number.isInteger(observed) || below < 0 || observed <= 0 || below > observed) return null;
  if (observedTotal != null && observed > observedTotal) return null;
  if (classTotal != null && (observed > classTotal || (observedTotal != null && observedTotal > classTotal))) return null;
  return { skill: skillFor(sourceHeading), sourceHeading, observed, below, metric: 'provider support threshold' };
}

function aggregateFor(values, columns, context) {
  const sourceHeading = values[0]?.text;
  if (!sourceHeading || !values[0].confidentlyRead || !columns[1].trusted || !AGGREGATE_METRIC.test(columns[1].text)) return null;
  const reading = values[1];
  if (!reading?.confidentlyRead) return null;
  const data = reading.text.match(/^(\d{1,3})\s*(?:\/|of)\s*(\d{1,3})$/i);
  const total = data ? Number(data[2]) : context.observedTotal;
  const count = data ? Number(data[1]) : numberFor(reading.text);
  return learnerAggregate(sourceHeading, count, total, context);
}

function readAggregateCards(lines, report) {
  const context = setContextKey(contextFor(report, lines, []));
  const chunks = lines.slice(report.titleIndex + 1).flatMap((line) => headerGroups(line.tokens).map((chunk) => ({ ...chunk, y: line.center })));
  const skills = chunks.filter((chunk) => skillFor(chunk.text) || IXL_SKILL_HEADER.test(chunk.text));
  const countPattern = /^(\d{1,3})(?:\s*(?:\/|of)\s*(\d{1,3}))?\s+students?\s+(?:need(?:s)? (?:help|practice)|(?:are )?not yet proficient|(?:are )?struggling)$/i;
  const aggregates = [];
  for (const title of skills.filter((chunk) => chunk.trusted)) {
    const card = chunks.filter((chunk) => chunk.y > title.y && chunk.y < title.y + 200 && Math.abs(chunk.x - title.x) <= 28);
    const counts = [];
    for (const chunk of card) {
      const detail = chunk.text.match(countPattern);
      if (detail) {
        counts.push({ trusted: chunk.trusted, below: Number(detail[1]), observed: detail[2] ? Number(detail[2]) : context.observedTotal });
      } else if (!/^\d{1,3}\s*%(?:\s+(?:correct|proficient))?$/i.test(chunk.text)) {
        break;
      }
    }
    if (counts.length !== 1 || !counts[0].trusted) continue;
    const { below, observed } = counts[0];
    const aggregate = learnerAggregate(title.text, below, observed, context);
    if (aggregate) aggregates.push(aggregate);
  }
  return aggregates.length ? { context, rows: [], aggregates, unreadable: 0 } : null;
}

function readSkillsInRows(context, columns, lines) {
  const selectedStudent = context.kind === 'student-score-chart';
  const scoreIndex = columns.findIndex((column) => column.trusted && SMARTSCORE_HEADER.test(column.text));
  if (selectedStudent && (!context.studentLabel || scoreIndex < 1)) return null;
  const people = selectedStudent
    ? [{ label: context.studentLabel, index: scoreIndex }]
    : columns.slice(1).flatMap((column, index) => column.trusted && STUDENT_LABEL.test(column.text) && !isReportSummary(column.text) && !scoreColumn(column.text, 'smartscore')
      && !NON_SCORE_HEADER.test(column.text) && !TOTAL_HEADER.test(column.text) ? [{ label: column.text, index: index + 1 }] : []);
  if (!people.length) return null;
  const valuesByRow = lines.map((line) => valuesFor(line.tokens, columns));
  const isSkill = (values) => values[0].confidentlyRead && (skillFor(values[0].text) || IXL_SKILL_HEADER.test(values[0].text));
  const skillRows = valuesByRow.filter(isSkill);
  if (!skillRows.length) return null;
  return {
    context,
    rows: people.map(({ label, index }) => ({
      id: normalized(label), label, ambiguous: false,
      cells: skillRows.map((values) => readCell(values[index], context, values[0].text)),
    })),
    aggregates: [], unreadable: valuesByRow.filter(values => !isSkill(values) && values.slice(1).some(cell => cell.text)).length,
  };
}

export function readReportFrame(provider, tokens, previousContext) {
  const lines = linesFrom(tokens);
  const recognized = recognize(provider, lines);
  const report = recognized ?? (previousContext?.provider === provider ? previousContext : null);
  if (!report) return null;
  const aggregate = report.format === 'aggregate';
  const supportsSkillRows = report.kind === 'student-score-chart' || report.kind === 'score-grid';
  const isTableHeader = (line) => {
    const groups = headerGroups(line.tokens);
    return groups[0].trusted && groups.length > 1 && ((aggregate ? AGGREGATE_HEADER : NAME_HEADER).test(groups[0].text)
      || (supportsSkillRows && /^skills?$/i.test(groups[0].text)));
  };
  const headerIndex = lines.findIndex(isTableHeader);
  if (headerIndex < 0) return aggregate && recognized ? readAggregateCards(lines, report) : null;
  if (lines.slice(headerIndex + 1).some(isTableHeader)) return null;
  const columns = headerGroups(lines[headerIndex].tokens);
  const top = lines.slice(0, headerIndex);
  if (!recognized && top.some((line) => !/^(?:class|students?|class size|date range|dates?|period|filter|skill|topic|quiz|assignment|activity)\s*[:–-]/i.test(line.text))) return null;
  const ownContext = contextFor(report, top, columns);
  if (!recognized && ownContext.columnKey !== previousContext?.columnKey) return null;
  const context = setContextKey(ownContext);
  if (supportsSkillRows && /^skills?$/i.test(columns[0].text)) return readSkillsInRows(context, columns, lines.slice(headerIndex + 1));
  if (report.kind === 'student-score-chart') return null;
  if (aggregate) {
    if (!columns[1].trusted || !AGGREGATE_METRIC.test(columns[1].text)) return null;
    if (columns.slice(2).some((column) => AGGREGATE_METRIC.test(column.text))) return null;
    const summaries = lines.slice(headerIndex + 1).map((line) => aggregateFor(valuesFor(line.tokens, columns), columns, context)).filter(Boolean);
    return { context, rows: [], aggregates: summaries, unreadable: 0 };
  }

  const scoreColumns = columns.map((column, index) => index > 0 && column.trusted && (scoreColumn(column.text, report.format)
    || (provider === 'brainpop' && QUIZ_HEADER.test(column.text))) ? index : -1)
    .filter((index) => index >= 0);
  if (!scoreColumns.length) return null;
  const totalIndex = columns.findIndex((column) => column.trusted && TOTAL_HEADER.test(column.text));
  let unreadable = 0;
  const rows = [];
  for (const row of lines.slice(headerIndex + 1)) {
    const fields = valuesFor(row.tokens, columns);
    const label = fields[0]?.text;
    if (!label || isReportSummary(label)) continue;
    if (!fields[0].confidentlyRead || !/^[\p{L}][\p{L}\p{M}\p{N}\s,.'’_-]{0,78}$/u.test(label)) {
      unreadable += 1;
      continue;
    }
    const cells = scoreColumns.map((index) => readCell(fields[index], context, columns[index].text, fields[totalIndex]));
    rows.push({ id: normalized(label), label, cells, ambiguous: false });
  }
  if (report.format === 'proficiency' && !scoreColumns.some((index) => skillFor(columns[index].text) || /^proficiency$/i.test(columns[index].text))
    && !rows.some((row) => row.cells.some((cell) => cell.status === 'observed'))) return null;
  return { context, rows, aggregates: [], unreadable };
}

function identityCounts(keys) {
  const counts = new Map();
  for (const key of keys) counts.set(key, (counts.get(key) ?? 0) + 1);
  return counts;
}

function overlappingRows(review, frame) {
  const previous = review?.visibleRows ?? [];
  const oldNames = previous.map((row) => row.nameKey);
  const newNames = frame.rows.map((row) => row.id);
  if (frame.context.kind === 'student-score-chart' && frame.context.studentLabel && previous.length === 1
    && newNames.length === 1 && oldNames[0] === newNames[0]) return new Map([[0, previous[0].id]]);
  if (frame.viewportKey != null && review?.viewportKey === frame.viewportKey && oldNames.length === newNames.length
    && oldNames.every((name, index) => name === newNames[index])) {
    return new Map(previous.map((row, index) => [index, row.id]));
  }
  const matches = new Map();
  const previousCounts = identityCounts(oldNames);
  const currentCounts = identityCounts(newNames);
  const ambiguous = new Set((review?.rows ?? []).filter((row) => row.ambiguous).map((row) => row.nameKey));
  const oldIndexes = new Map(oldNames.map((name, index) => [name, index]));
  let run = [];
  function confirmRun() {
    if (run.length >= 2) {
      const first = run[0];
      const last = run.at(-1);
      const wholeView = run.length === oldNames.length || run.length === newNames.length;
      const scrollingDown = last.previousIndex === previous.length - 1 && first.index === 0;
      const scrollingUp = first.previousIndex === 0 && last.index === newNames.length - 1;
      if (wholeView || scrollingDown || scrollingUp) {
        for (const item of run) matches.set(item.index, previous[item.previousIndex].id);
      }
    }
    run = [];
  }
  for (const [index, name] of newNames.entries()) {
    const previousIndex = oldIndexes.get(name);
    if (ambiguous.has(name) || previousCounts.get(name) !== 1 || currentCounts.get(name) !== 1) {
      confirmRun();
      continue;
    }
    if (run.length && previousIndex !== run.at(-1).previousIndex + 1) confirmRun();
    run.push({ index, previousIndex });
  }
  confirmRun();
  return matches;
}

function combineCells(older, incoming) {
  const cells = new Map((older ?? []).map((cell) => [normalized(cell.heading), cell]));
  for (const cell of incoming) {
    const key = normalized(cell.heading);
    const prior = cells.get(key);
    if (prior?.status === 'conflict') continue;
    if (prior?.status !== 'observed') {
      cells.set(key, cell);
    } else if (cell.status === 'observed' && (prior.type !== cell.type || prior.value !== cell.value || prior.maximum !== cell.maximum)) {
      cells.set(key, { ...prior, status: 'conflict' });
    }
  }
  return [...cells.values()];
}

export function requiresReportConfirmation(review, frame) {
  if (!review || review.context.key !== frame.context.key || (review.sample === true) !== (frame.sample === true)) return true;
  if (frame.viewportKey != null && frame.viewportKey === review.viewportKey) return false;
  if (!frame.context.classLabel || !frame.context.period || frame.context.uncertainLabels?.length) return true;
  if (frame.context.identityLabels.some((entry) => entry.label === 'Filter')) return false;
  return overlappingRows(review, frame).size < 2;
}

export function mergeFrame(review, frame) {
  if (!frame) return review;
  if (review && requiresReportConfirmation(review, frame)) return { ...review, pending: frame };
  const previous = new Map((review?.rows ?? []).map((row) => [row.id, row]));
  const matches = overlappingRows(review, frame);
  let lastId = review?.lastId ?? 0;
  const visibleRows = frame.rows.map((row, rowIndex) => {
    const id = matches.get(rowIndex) ?? ('row-' + (++lastId));
    const older = previous.get(id);
    const cells = combineCells(older?.cells, row.cells);
    const current = { ...row, nameKey: row.id, id, cells, ambiguous: older?.ambiguous === true };
    previous.set(id, current);
    return { nameKey: row.id, id };
  });
  const names = identityCounts([...previous.values()].map((row) => row.nameKey));
  const rows = [...previous.values()].map((row) => ({ ...row, ambiguous: row.ambiguous || names.get(row.nameKey) > 1 }));
  const aggregates = new Map((review?.aggregates ?? []).map((entry) => [entry.sourceHeading, entry]));
  for (const entry of frame.aggregates) {
    const prior = aggregates.get(entry.sourceHeading);
    if (!prior) {
      aggregates.set(entry.sourceHeading, entry);
    } else if (prior.below !== entry.below || prior.observed !== entry.observed) {
      aggregates.set(entry.sourceHeading, { ...entry, conflict: true });
    }
  }
  return {
    context: frame.context,
    sample: frame.sample === true,
    rows, visibleRows, viewportKey: frame.viewportKey, lastId,
    aggregates: [...aggregates.values()],
    unreadable: Math.max(review?.unreadable ?? 0, frame.unreadable),
    warnings: [...new Set([...(review?.warnings ?? []), ...(frame.warnings ?? [])])],
    pending: null,
  };
}

function belowTarget(cell, target) {
  if (cell.type === 'proficiency') return /^(no|partial|gained some) proficiency$/i.test(cell.value);
  return cell.maximum > 0 && cell.value / cell.maximum * 100 < target;
}

function confirmedMapping(mappings, sourceHeading) {
  if (!sourceHeading || !Object.hasOwn(mappings, sourceHeading)) return null;
  const mapping = mappings[sourceHeading];
  return mapping?.id && mapping.label && mapping.action ? mapping : null;
}

function targetMetric(cell, target) {
  if (cell.type === 'proficiency') return 'full diagnostic proficiency';
  if (!Number.isFinite(target) || target < 0 || target > 100) return '';
  if (cell.type === 'smartscore') return 'SmartScore ' + target;
  const threshold = cell.type === 'percent' ? target + '%' : target + '% of ' + cell.maximum + ' points';
  const heading = normalized(cell.heading);
  if (heading === 'overall score') return threshold + ' on the overall score';
  if (QUIZ_HEADER.test(heading)) return threshold + ' on the quiz score';
  if (heading === 'points earned') return threshold + ' on points earned';
  if (heading === 'correct') return threshold + ' on correct responses';
  if (/^results?$/.test(heading)) return threshold + ' on the reported result';
  return threshold;
}

function countBySkill(rows, aggregates, target, mappings) {
  const groups = new Map();
  for (const row of rows) {
    if (row.ambiguous) continue;
    const seen = new Set();
    for (const cell of row.cells) {
      const mapping = confirmedMapping(mappings, cell.sourceHeading);
      const metric = targetMetric(cell, target);
      if (!mapping || !metric || cell.status !== 'observed') continue;
      const key = JSON.stringify([cell.sourceHeading, normalized(cell.heading), metric]);
      if (seen.has(key)) continue;
      seen.add(key);
      if (!groups.has(key)) groups.set(key, {
        id: key, skill: mapping.id, label: mapping.label, action: mapping.action, metric,
        sourceHeading: cell.sourceHeading, observed: 0, below: 0, learnerLevel: true,
      });
      const entry = groups.get(key);
      entry.observed += 1;
      if (belowTarget(cell, target)) entry.below += 1;
    }
  }
  const results = [...groups.values()];
  for (const entry of aggregates) {
    const mapping = confirmedMapping(mappings, entry.sourceHeading);
    if (!mapping || entry.conflict || entry.metric !== 'provider support threshold') continue;
    if (!Number.isInteger(entry.observed) || !Number.isInteger(entry.below) || entry.below < 0 || entry.below > entry.observed) continue;
    results.push({ ...entry, id: JSON.stringify([entry.sourceHeading, entry.metric]), skill: mapping.id,
      label: mapping.label, action: mapping.action, learnerLevel: false });
  }
  return results.filter((entry) => entry.below > 0).sort((a, b) => b.below - a.below || a.id.localeCompare(b.id));
}

export function makeReview(evidence, { target, gradeTarget = target, points, mode, classSize, skillMappings = {} }) {
  if (!evidence) return { summary: '', suggestions: [], targeted: [], growth: [], grades: [], skills: [], classTotal: null };
  const { rows, context, aggregates } = evidence;
  const confirmedSize = Number.isInteger(classSize) && classSize > 0 ? classSize : null;
  const consistentSize = confirmedSize && (context.classTotal == null || confirmedSize === context.classTotal)
    && (context.observedTotal == null || context.observedTotal <= confirmedSize)
    && rows.filter((row) => !row.ambiguous).length <= confirmedSize;
  const skills = countBySkill(rows, aggregates, target, skillMappings);
  const prefix = context.source + ' ' + context.name + ' — ';
  const suggestions = [];
  const targeted = [];
  for (const entry of skills) {
    const { observed, below, label, action, metric } = entry;
    if (consistentSize && observed <= confirmedSize && observed >= 5 && observed * 3 >= confirmedSize * 2 && below * 3 >= confirmedSize) {
      const support = below + ' of ' + observed + ' observed below ' + metric + ', class size ' + confirmedSize;
      const text = 'Reteach ' + label + ' (' + support + '). ' + action;
      const shortNote = label + ' (' + below + '/' + observed + ' below ' + metric + ', class ' + confirmedSize + '). ' + action;
      suggestions.push({ ...entry, classSize: confirmedSize, text, note: prefix + text, shortNote });
    } else if (entry.learnerLevel) {
      const audience = below === 1 ? 'Individual support' : below <= 5 ? 'Small-group support' : 'Support for observed learners';
      const text = audience + ' in ' + label + '. ' + below + ' of ' + observed + ' observed below ' + metric + '.';
      targeted.push({ ...entry, text });
    }
  }
  let summary = '';
  for (const suggestion of suggestions) {
    const next = summary ? summary + ' ' + suggestion.text : suggestion.note;
    if (next.length > 600) break;
    summary = next;
  }
  const growth = rows.flatMap((row) => {
    if (row.ambiguous) return [];
    const observed = row.cells.filter((cell) => cell.status === 'observed' && targetMetric(cell, target)
      && confirmedMapping(skillMappings, cell.sourceHeading))
      .sort((a, b) => a.sourceHeading.localeCompare(b.sourceHeading) || a.heading.localeCompare(b.heading));
    const needsPractice = observed.find((cell) => belowTarget(cell, target));
    const evidence = needsPractice ?? observed[0];
    if (!evidence) return [];
    const { id, label, action } = confirmedMapping(skillMappings, evidence.sourceHeading);
    const plan = needsPractice
      ? 'Focus on ' + label + '. ' + action + ' Aim for two independently explained examples. Check in after the next practice session.'
      : 'Extend ' + label + '. ' + action + ' Then explain how the same skill applies to a new example. Check in after the next practice session.';
    return [{ id: row.id, label: row.label, skill: id, skillLabel: label, evidence, metric: targetMetric(evidence, target), plan }];
  });
  const gradeSettingsValid = Number.isFinite(points) && points > 0 && points <= 1000 && (mode === 'proportional'
    || (mode === 'goal' && Number.isFinite(gradeTarget) && gradeTarget >= 0 && gradeTarget <= 100));
  const grades = rows.flatMap((row) => row.cells.map((cell, index) => {
    const scorable = gradeSettingsValid && !row.ambiguous && cell.type !== 'proficiency' && cell.status === 'observed';
    const earned = scorable ? cell.value / cell.maximum : null;
    const grade = earned == null ? null : mode === 'goal'
      ? (earned * 100 >= gradeTarget ? points : 0)
      : Math.round(earned * points * 100) / 100;
    return {
      ...cell, id: row.id + ':' + index, rowId: row.id, cellIndex: index, label: row.label, draft: grade,
      status: row.ambiguous ? 'ambiguous' : cell.status,
    };
  }));
  return { summary, suggestions, targeted, growth, grades, skills, classTotal: context.classTotal };
}
