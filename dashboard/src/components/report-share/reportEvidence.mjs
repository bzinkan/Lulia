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
const NON_SCORE_HEADER = /^(time|time spent|questions|question count|activity|activities|status|completion|completed|progress|average time)$/i;
const SCORE_HEADER = /^(scores?|score \(%\)|percentage|percent(?:age)? score|points earned|smartscore|proficiency|correct|result|results)$/i;
const SMARTSCORE_HEADER = /^smart\s*score(?:\s*\(0[ –-]100\))?$/i;
const IXL_SKILL_HEADER = /^[A-Z]{1,3}\.\d{1,3}(?:\s+\p{L}[\p{L}\s-]{1,100})?$/iu;
const AGGREGATE_HEADER = /^(skills?|writing skills?|topics?|trouble spots?)$/i;
const STUDENT_LABEL = /^[\p{L}][\p{L}\p{M}.'’,-]+(?:\s+[\p{L}][\p{L}\p{M}.'’,-]+)+$/u;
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
    } else {
      groups.push({ text: clean(token.text), x: token.x, right });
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
  const likelyHeader = lines.slice(0, 24).map((line) => stripProvider(line.text, config.name));
  const report = config.reports.find((item) => likelyHeader.some((text) => item[2].test(text)));
  return report ? { provider, kind: report[0], name: report[1], format: report[3], source: config.name } : null;
}

export function detectReport(provider, tokens) {
  return recognize(provider, linesFrom(tokens));
}

function prefixedLine(lines, pattern) {
  return lines.map((line) => line.text.match(pattern)?.[1]).find(Boolean) ?? '';
}

function contextFor(report, top, columns) {
  const observedTopic = prefixedLine(top, /^(?:topic|skill|quiz)\s*[:–-]\s*(.{1,120})$/i);
  const title = observedTopic || prefixedLine(top, /^(?:assignment|activity)\s*[:–-]\s*(.{1,120})$/i)
    || (!columns.length ? '' : top.find((line) => skillFor(line.text))?.text) || '';
  const classLabel = prefixedLine(top, /^class\s*[:–-]\s*(.{1,100})$/i);
  const period = prefixedLine(top, /^(?:date range|dates?|period|filter)\s*[:–-]\s*(.{1,100})$/i);
  const selectedStudent = prefixedLine(top.filter((line) => line.tokens.every((token) => token.confidence >= 80)), /^student\s*[:–-]\s*(.{1,80})$/i);
  const studentLabel = STUDENT_LABEL.test(selectedStudent) && !/^all students$/i.test(selectedStudent) ? selectedStudent : '';
  const totalText = prefixedLine(top, /^(?:students|class size)\s*[:–-]\s*(\d{1,3})$/i);
  return {
    ...report, title, classLabel, period, studentLabel, classTotal: totalText ? Number(totalText) : null,
    skill: skillFor(report.provider === 'brainpop' ? observedTopic : title),
    columnKey: JSON.stringify(columns.map((column) => normalized(column.text))),
  };
}

function setContextKey(context) {
  return { ...context, key: JSON.stringify([
    context.provider, context.kind, normalized(context.title), normalized(context.classLabel),
    normalized(context.period), normalized(context.studentLabel), context.columnKey,
  ]) };
}

function retainContext(context, previous) {
  if (!previous || previous.provider !== context.provider || previous.kind !== context.kind || previous.columnKey !== context.columnKey) {
    return setContextKey(context);
  }
  const contextChanged = (context.title && normalized(context.title) !== normalized(previous.title))
    || (context.classLabel && normalized(context.classLabel) !== normalized(previous.classLabel))
    || (context.period && normalized(context.period) !== normalized(previous.period))
    || (context.studentLabel && normalized(context.studentLabel) !== normalized(previous.studentLabel));
  if (contextChanged) return setContextKey(context);
  return setContextKey({
    ...context, title: context.title || previous.title, classLabel: context.classLabel || previous.classLabel,
    period: context.period || previous.period, classTotal: context.classTotal ?? previous.classTotal,
    skill: context.skill || previous.skill,
  });
}

function numberFor(text) {
  return /^\d{1,4}(?:\.\d{1,2})?$/.test(clean(text)) ? Number(text) : null;
}

function readCell(cell, context, heading, possible) {
  const type = context.format;
  const skill = skillFor(heading) || context.skill;
  const raw = cell.text;
  const base = { skill, heading, type, value: null, maximum: null, status: 'pending' };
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
  const value = split ? Number(split[1]) : numberFor(percent ? raw.replace(/%$/, '').trim() : raw);
  const maximum = split ? Number(split[2]) : percent || /%|percent/i.test(heading)
    ? 100
    : possible?.confidentlyRead ? numberFor(possible.text) : null;
  if (value == null || maximum == null || maximum <= 0 || value > maximum) return base;
  return { ...base, value, maximum, type: type === 'score' && (percent || /%|percent/i.test(heading)) ? 'percent' : type, status: 'observed' };
}

function scoreColumn(header, format) {
  if (TOTAL_HEADER.test(header) || NON_SCORE_HEADER.test(header)) return false;
  if (format === 'smartscore') return SMARTSCORE_HEADER.test(header) || Boolean(skillFor(header)) || IXL_SKILL_HEADER.test(header);
  return format === 'proficiency' || SCORE_HEADER.test(header) || Boolean(skillFor(header));
}

function aggregateFor(values, columns, context) {
  const skill = skillFor(values[0]?.text);
  if (!skill || !values[0].confidentlyRead) return null;
  const reading = values[1];
  if (!reading?.confidentlyRead) return null;
  const data = reading.text.match(/^(\d{1,3})\s*(?:\/|of)\s*(\d{1,3})$/i);
  const total = data ? Number(data[2]) : context.classTotal;
  const count = data ? Number(data[1]) : numberFor(reading.text);
  const type = columns[1].text;
  const isBelow = /below|need|struggl|trouble|incorrect/i.test(type);
  if (count == null || !Number.isInteger(count) || total == null || count > total || total <= 0) return null;
  return { skill, observed: total, below: isBelow ? count : total - count };
}

function readAggregateCards(lines, report) {
  const context = setContextKey(contextFor(report, lines, []));
  const chunks = lines.flatMap((line) => headerGroups(line.tokens).map((chunk) => ({ ...chunk, y: line.center })));
  const skills = chunks.filter((chunk) => skillFor(chunk.text));
  const aggregates = [];
  for (const title of skills) {
    const next = skills.filter((candidate) => Math.abs(candidate.x - title.x) < 100 && candidate.y > title.y)
      .sort((a, b) => a.y - b.y)[0];
    const card = chunks.filter((chunk) => chunk.y > title.y && chunk.y < (next?.y ?? title.y + 200)
      && Math.abs(chunk.x - title.x) < 100);
    const detail = card.map((chunk) => chunk.text.match(/^(\d{1,3})(?:\s*(?:\/|of)\s*(\d{1,3}))?\s+students?\s+(?:need(?:s)? (?:help|practice)|(?:are )?not yet proficient|(?:are )?struggl(?:e|ing))/i)).find(Boolean);
    const observed = detail?.[2] ? Number(detail[2]) : context.classTotal;
    const below = detail?.[1] ? Number(detail[1]) : null;
    const percentage = report.provider === 'quill' ? card.map((chunk) => chunk.text.match(/^(\d{1,3})(?:\s*)%(?:\s+(?:correct|proficient))?$/i)).find(Boolean) : null;
    const percentCorrect = percentage && Number(percentage[1]) <= 100 ? Number(percentage[1]) : null;
    if ((observed > 0 && below != null && below <= observed) || (observed == null && (below != null || percentCorrect != null))) {
      aggregates.push({ skill: skillFor(title.text), observed, below, percentCorrect });
    }
  }
  return aggregates.length ? { context, rows: [], aggregates, unreadable: 0 } : null;
}

function readSkillsInRows(context, columns, lines) {
  const selectedStudent = context.kind === 'student-score-chart';
  const scoreIndex = columns.findIndex((column) => SMARTSCORE_HEADER.test(column.text));
  if (selectedStudent && (!context.studentLabel || scoreIndex < 1)) return null;
  const people = selectedStudent
    ? [{ label: context.studentLabel, index: scoreIndex }]
    : columns.slice(1).flatMap((column, index) => STUDENT_LABEL.test(column.text) && !scoreColumn(column.text, 'smartscore')
      && !NON_SCORE_HEADER.test(column.text) && !TOTAL_HEADER.test(column.text) ? [{ label: column.text, index: index + 1 }] : []);
  if (!people.length) return null;
  const skillRows = lines.map((line) => valuesFor(line.tokens, columns))
    .filter((values) => values[0].confidentlyRead && (skillFor(values[0].text) || IXL_SKILL_HEADER.test(values[0].text)));
  if (!skillRows.length) return null;
  return {
    context,
    rows: people.map(({ label, index }) => ({
      id: normalized(label), label, ambiguous: false,
      cells: skillRows.map((values) => readCell(values[index], context, values[0].text)),
    })),
    aggregates: [], unreadable: 0,
  };
}

export function readReportFrame(provider, tokens, previousContext) {
  const lines = linesFrom(tokens);
  const recognized = recognize(provider, lines);
  const report = recognized ?? (previousContext?.provider === provider ? previousContext : null);
  if (!report) return null;
  const aggregate = report.format === 'aggregate';
  const supportsSkillRows = report.kind === 'student-score-chart' || report.kind === 'score-grid';
  const headerIndex = lines.findIndex((line) => {
    if (line.tokens[0]?.confidence < 80) return false;
    const groups = headerGroups(line.tokens);
    return groups.length > 1 && ((aggregate ? AGGREGATE_HEADER : NAME_HEADER).test(groups[0].text)
      || (supportsSkillRows && /^skills?$/i.test(groups[0].text)));
  });
  if (headerIndex < 0) return aggregate && recognized ? readAggregateCards(lines, report) : null;
  const columns = headerGroups(lines[headerIndex].tokens);
  const top = lines.slice(0, headerIndex);
  const ownContext = contextFor(report, top, columns);
  if (!recognized && ownContext.columnKey !== previousContext?.columnKey) return null;
  const context = retainContext(ownContext, previousContext);
  if (supportsSkillRows && /^skills?$/i.test(columns[0].text)) return readSkillsInRows(context, columns, lines.slice(headerIndex + 1));
  if (report.kind === 'student-score-chart') return null;
  if (aggregate) {
    if (!/proficien|struggl|need|below|incorrect|correct/i.test(columns[1].text)) return null;
    const summaries = lines.slice(headerIndex + 1).map((line) => aggregateFor(valuesFor(line.tokens, columns), columns, context)).filter(Boolean);
    return { context, rows: [], aggregates: summaries, unreadable: 0 };
  }

  const scoreColumns = columns.map((column, index) => index > 0 && (scoreColumn(column.text, report.format)
    || (provider === 'brainpop' && /^(overall score|quiz(?: score)?|quiz score \(%\))$/i.test(column.text))) ? index : -1)
    .filter((index) => index >= 0);
  if (!scoreColumns.length) return null;
  const totalIndex = columns.findIndex((column) => TOTAL_HEADER.test(column.text));
  let unreadable = 0;
  const rows = [];
  for (const row of lines.slice(headerIndex + 1)) {
    const fields = valuesFor(row.tokens, columns);
    const label = fields[0]?.text;
    if (!label || /^(sub)?total|^average\b|^(previous|next|results|rows|page)\b/i.test(label)) continue;
    if (!fields[0].confidentlyRead || !/^[\p{L}\p{N}][\p{L}\p{M}\p{N}\s,.'’_-]{1,78}$/u.test(label)) {
      unreadable += 1;
      continue;
    }
    const cells = scoreColumns.map((index) => readCell(fields[index], context, columns[index].text, fields[totalIndex]));
    rows.push({ id: normalized(label), label, cells, ambiguous: false });
  }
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
  const oldIndexes = new Map(oldNames.map((name, index) => [name, index]));
  let run = [];
  function confirmRun() {
    if (run.length >= 2) for (const item of run) matches.set(item.index, previous[item.previousIndex].id);
    run = [];
  }
  for (const [index, name] of newNames.entries()) {
    const previousIndex = oldIndexes.get(name);
    if (previousCounts.get(name) !== 1 || currentCounts.get(name) !== 1) {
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
    } else if (cell.status === 'observed' && (prior.value !== cell.value || prior.maximum !== cell.maximum)) {
      cells.set(key, { ...prior, status: 'conflict' });
    }
  }
  return [...cells.values()];
}

export function mergeFrame(review, frame) {
  if (!frame) return review;
  if (review && review.context.key !== frame.context.key) return { ...review, pending: frame };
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
  const aggregates = new Map((review?.aggregates ?? []).map((entry) => [entry.skill, entry]));
  for (const entry of frame.aggregates) {
    const prior = aggregates.get(entry.skill);
    if (!prior) {
      aggregates.set(entry.skill, entry);
    } else if (prior.below !== entry.below || prior.observed !== entry.observed || prior.percentCorrect !== entry.percentCorrect) {
      aggregates.set(entry.skill, { ...entry, conflict: true });
    }
  }
  return {
    context: frame.context,
    rows, visibleRows, viewportKey: frame.viewportKey, lastId,
    aggregates: [...aggregates.values()],
    unreadable: Math.max(review?.unreadable ?? 0, frame.unreadable),
    pending: null,
  };
}

function belowTarget(cell, target) {
  if (cell.type === 'proficiency') return /^(no|partial|gained some) proficiency$/i.test(cell.value);
  return cell.maximum > 0 && cell.value / cell.maximum * 100 < target;
}

function countBySkill(rows, aggregates, target) {
  const bySkill = new Map(aggregates.filter((entry) => !entry.conflict).map((entry) => [entry.skill, { ...entry }]));
  for (const row of rows) {
    if (row.ambiguous) continue;
    const seen = new Set();
    for (const cell of row.cells) {
      if (!cell.skill || cell.status !== 'observed' || seen.has(cell.skill)) continue;
      seen.add(cell.skill);
      if (!bySkill.has(cell.skill)) bySkill.set(cell.skill, { skill: cell.skill, observed: 0, below: 0 });
      const entry = bySkill.get(cell.skill);
      entry.observed += 1;
      if (belowTarget(cell, target)) entry.below += 1;
    }
  }
  return [...bySkill.values()].filter((entry) => entry.below > 0 || (entry.percentCorrect != null && entry.percentCorrect < target))
    .sort((a, b) => (b.below ?? 0) - (a.below ?? 0));
}

export function makeReview(evidence, { target, points, mode }) {
  if (!evidence) return { summary: '', suggestions: [], growth: [], grades: [], skills: [], classTotal: null };
  const { rows, context, aggregates } = evidence;
  const skills = countBySkill(rows, aggregates, target);
  const prefix = context.source + ' ' + context.name + ' — ';
  const suggestions = skills.filter((entry) => entry.observed >= 3 || entry.below >= 3
    || (entry.observed == null && entry.percentCorrect != null && entry.percentCorrect < target))
    .map(({ skill, observed, below, percentCorrect }) => {
      const [label, , action] = catalog[skill];
      const support = observed != null && below != null ? below + ' of ' + observed + ' observed below target'
        : [below != null ? below + ' students need practice' : '', percentCorrect != null ? percentCorrect + '% correct' : '', 'class size not shown'].filter(Boolean).join(', ');
      const text = 'Reteach ' + label.toLowerCase() + ' (' + support + '). ' + action + ' Follow up with a short exit ticket.';
      return { skill, label, text, note: prefix + text };
    });
  let summary = prefix;
  for (const suggestion of suggestions) {
    const next = summary + (summary === prefix ? '' : ' ') + suggestion.text;
    if (next.length > 600) break;
    summary = next;
  }
  const growth = rows.flatMap((row) => {
    if (row.ambiguous) return [];
    const observed = row.cells.filter((cell) => cell.skill && cell.status === 'observed');
    const needsPractice = observed.find((cell) => belowTarget(cell, target));
    const evidence = needsPractice ?? observed[0];
    if (!evidence) return [];
    const [label, , action] = catalog[evidence.skill];
    const plan = needsPractice
      ? 'Focus on ' + label.toLowerCase() + '. ' + action + ' Aim for two independently explained examples. Check in after the next practice session.'
      : 'Extend ' + label.toLowerCase() + '. ' + action + ' Then explain how the same skill applies to a new example. Check in after the next practice session.';
    return [{
      id: row.id,
      label: row.label,
      skill: evidence.skill,
      evidence,
      plan,
    }];
  });
  const grades = rows.flatMap((row) => row.cells.map((cell, index) => {
    const scorable = !row.ambiguous && cell.type !== 'proficiency' && cell.status === 'observed';
    const earned = scorable ? cell.value / cell.maximum : null;
    const grade = earned == null ? null : mode === 'goal'
      ? (earned * 100 >= target ? points : 0)
      : Math.round(earned * points * 100) / 100;
    return {
      ...cell, id: row.id + ':' + index, rowId: row.id, cellIndex: index, label: row.label, draft: grade,
      status: row.ambiguous ? 'ambiguous' : cell.status,
    };
  }));
  return {
    summary: summary === prefix ? '' : summary,
    suggestions, growth, grades, skills, classTotal: context.classTotal,
  };
}
