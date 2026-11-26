import { csvRows, parseReportExport, reportDate, validReportPeriod } from './reportImport.mjs';
import { learnersInClass, practiceForLearner } from './studentPractice.mjs';

const uniqueLabels = values => [...new Set(values.filter(Boolean))].sort((a,b) => a.localeCompare(b));

export function parseIxl(text) {
  const report = parseReportExport('ixl', text);
  // Some exported grids declare filters above the table rather than in row columns.
  for (const field of ['classLabel','subject','grade']) {
    const value = report.filters[field];
    if (value && !/^all\b/i.test(value) && !report.records.some(r => r[field])) {
      for (const record of report.records) record[field] = value;
    }
  }
  const titles = new Map();
  for (const row of report.records) {
    const normalized = row.itemTitle.toLowerCase();
    if (!titles.has(normalized)) titles.set(normalized,row.itemTitle);
    row.itemTitle = titles.get(normalized);
  }
  return {...report,privateLabels:sourceLabels(report.records),classes:uniqueLabels(report.records.map(r => r.classLabel)),grades:uniqueLabels(report.records.map(r => r.grade)),
    subjects:uniqueLabels(report.records.map(r => r.subject))};
}

// NWEA comprehensive/combined assessment CSVs and the documented IXL MAP
// import use TestRITScore for the overall score. Goal*RitScore is a subscore.
const mapHeaders = {
  id:['studentid','studentnumber','studentexternalid','localstudentid'],
  first:['studentfirstname','firstname'],last:['studentlastname','lastname'],
  name:['studentname','student','name','learner'],
  subject:['subject','testsubject'],course:['course','coursename'],test:['testname','assessmentname','test'],
  rit:['testritscore','ritscore','rit','overallrit','overallritscore','overalltestritscore'],
  term:['termname','testtermname','testingterm','testterm','term','season'],
  year:['academicyear','schoolyear'],date:['teststartdate','testdate','assessmentdate'],
  school:['schoolname','school'],classLabel:['classname','class','classroom'],grade:['grade','studentgrade'],
  official:['growthmeasureyn','growthmeasurementyn'],
};

function headerPositions(row) {
  const names = row.map(h => h.toLowerCase().replace(/[^a-z0-9]/g,''));
  const fields = {};
  for (const [field,aliases] of Object.entries(mapHeaders)) {
    const indices = names.flatMap((name,index) => aliases.includes(name) ? [index] : []);
    fields[field] = indices.length > 1 ? -2 : indices[0] ?? -1;
  }
  return fields;
}

function subjectKind(value) {
  const words = value.toLowerCase().replace(/[_:/-]+/g,' ');
  if (/\b(?:math|maths|mathematics|algebra|geometry)\b/.test(words)) return 'math';
  if (/\b(?:science|biology)\b/.test(words)) return 'science';
  if (/\b(?:reading|literatura)\b/.test(words)) return 'reading';
  if (/\b(?:language usage|writing|grammar)\b/.test(words)) return 'language usage';
  if (/\b(?:english|ela|language arts|literacy)\b/.test(words)) return 'language arts';
  return '';
}

function comparableSubjects(source, scope) {
  if (source === scope) return true;
  const a = subjectKind(source), b = subjectKind(scope);
  return Boolean(a && b && (a === b || (b === 'language arts' && ['reading','language usage'].includes(a))));
}

export function parseMap(text) {
  const rows = csvRows(text);
  let at;
  const header = rows.slice(0,20).findIndex(row => {
    at = headerPositions(row);
    return at.rit !== -1 && (at.name !== -1 || at.id !== -1 || (at.first !== -1 && at.last !== -1));
  });
  if (header < 0 || [at.subject,at.course,at.test].every(index => index === -1)) {
    throw new Error('Choose a MAP CSV with student names or IDs, a subject or test name, and the overall TestRITScore or RIT Score.');
  }
  if (Object.values(at).includes(-2)) throw new Error('The MAP CSV has competing headings for one field. Keep one overall score and one identifier column.');
  const assessments = new Map(), records = [];
  let omitted = 0;
  for (const [slot,row] of rows.slice(header+1).entries()) {
    if (row.length > rows[header].length) throw new Error('A MAP row is wider than its header. Check the export.');
    const val = field => row[at[field]] || '';
    const id = val('id'), name = val('name') || [val('first'),val('last')].filter(Boolean).join(' ');
    const course = val('course'), test = val('test');
    const discipline = subjectKind(test) || subjectKind(course);
    const subject = val('subject') || discipline;
    const date = reportDate(val('date'));
    // Honor NWEA's official growth-test designation when the export supplies it.
    if ((!id && !name) || !subject || (val('subject') && discipline && subjectKind(subject) && !comparableSubjects(discipline,subject)) ||
        (at.official >= 0 && !/^(?:true|y|yes|1)$/i.test(val('official'))) ||
        (at.date >= 0 && !date) || !/^\d{1,3}$/.test(val('rit'))) { omitted++; continue; }
    const rit = Number(val('rit'));
    if (rit < 1 || rit > 400) { omitted++; continue; }
    let term = val('term');
    if (term && !/\d{4}/.test(term)) {
      const year = val('year') || date.slice(0,4);
      if (year) term += ' ' + year;
    }
    // Without a term, different dated administrations must stay separate.
    if (!term && date) term = date;
    const school = val('school'), classLabel = val('classLabel'), grade = val('grade');
    const key = JSON.stringify([subject,term,course,test,school,classLabel,grade]);
    const cohort = [school,classLabel,grade && 'Grade ' + grade].filter(Boolean).join(' · ');
    const testLabel = uniqueLabels([course,test]).join(' · ');
    if (!assessments.has(key)) assessments.set(key,{key,subject,term,test:testLabel,discipline,cohort});
    records.push({student:id || name.toLowerCase(),displayName:(name || id).toLowerCase(),sourceName:name || id,
      sourceSlot:slot,stableId:Boolean(id),classLabel:'',assessment:key,date,score:rit});
  }
  if (!records.length) throw new Error('The MAP CSV contains no usable overall RIT scores for a named subject or test.');
  return {records,privateLabels:sourceLabels(records),assessments:[...assessments.values()],omitted,dated:at.date >= 0};
}

function nameKey(value) {
  const name = String(value || '').trim();
  const parts = name.split(',');
  const ordered = parts.length === 2 ? parts[1] + ' ' + parts[0] : name;
  return ordered.normalize('NFKC').toLowerCase().replace(/[’‘]/g,"'").replace(/\s+/g,' ').trim();
}

function groupBy(items, keyOf) {
  const grouped = new Map();
  for (const item of items) {
    const key = keyOf(item);
    if (!grouped.has(key)) grouped.set(key,[]);
    grouped.get(key).push(item);
  }
  return grouped;
}

// IDs issued by different platforms have different meanings. Only a unique
// full-name match within the selected class links sources automatically.
function matchSource(source, people, roster, overrides) {
  const byName = groupBy(roster,s => nameKey(s.display_name));
  const bySource = groupBy(people,p => nameKey(p.records[0].sourceName));
  const indistinguishable = new Set();
  for (const [name,group] of bySource) {
    if (group.length > 1 && group.some(p => !p.records[0].stableId)) indistinguishable.add(name);
  }
  const allowed = new Set(roster.map(s => s.student_id));
  const matches = people.map(person => {
    const key = source + ':' + person.key;
    const name = nameKey(person.records[0].sourceName);
    const candidates = byName.get(name) || [];
    const skipped = overrides[key] === 'skip';
    const sameName = bySource.get(name);
    const blocked = person.ambiguous || indistinguishable.has(name);
    let student_id = null, reason = '';
    if (skipped) reason = 'Skipped by teacher.';
    else if (blocked) reason = 'This export contains indistinguishable or conflicting student records.';
    else if (Object.hasOwn(overrides,key)) {
      if (allowed.has(overrides[key])) student_id = overrides[key];
      else reason = 'Choose a student in this class.';
    } else if (sameName.length > 1 || candidates.length > 1) reason = 'More than one student has this name.';
    else if (candidates.length === 1 && /\S\s+\S/.test(name)) student_id = candidates[0].student_id;
    else reason = 'Choose the matching student or skip this entry.';
    return {person,key,label:person.label,source,student_id,reason,skipped,blocked};
  });
  let conflicts = 0;
  for (const [id,duplicates] of groupBy(matches,m => m.student_id)) {
    if (!id || duplicates.length <= 1) continue;
    conflicts += duplicates.length;
    for (const match of duplicates) {
      match.student_id = null;
      match.reason = 'Two entries from this file map to this student. Choose a different match or skip an entry.';
    }
  }
  return {matches,conflicts};
}

function latestRit(person) {
  if (!person) return {rit:null,map_date:null,ambiguous:0};
  const rows = person.records;
  const last = rows.reduce((day,r) => r.date > day ? r.date : day,'');
  const scores = new Set(rows.filter(r => r.date === last).map(r => r.score));
  return scores.size === 1 ? {rit:[...scores][0],map_date:last || null,ambiguous:0} : {rit:null,map_date:null,ambiguous:1};
}

function words(text) {
  return text.normalize('NFKC').toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
}

// Index the file once so reviewing each skill does not scan a district roster.
function indexLabels(labels) {
  const byLength = new Map();
  for (const label of labels) {
    if (!label || label.length > 350 || (!/\p{L}/u.test(label) && !/^\d{5,}$/.test(label))) continue;
    for (const value of [label,nameKey(label)]) {
      const tokens = words(value);
      if (!byLength.has(tokens.length)) byLength.set(tokens.length,new Set());
      byLength.get(tokens.length).add(tokens.join(' '));
    }
  }
  return byLength;
}

function sourceLabels(records) {
  const labels = new Set();
  for (const row of records) {
    labels.add(row.sourceName);
    if (row.stableId) labels.add(row.student);
  }
  return indexLabels(labels);
}

function isInstructionalLabel(text, maxLength, indexes) {
  if (typeof text !== 'string' || !text.trim() || text.length > maxLength || /[\p{C}\p{Zl}\p{Zp}]/u.test(text) ||
      /@|:\/\/|\bwww\.|\b[\w-]+\.[a-z]{2,}\b|[<>]|\d{6,}|\b\d{3}-\d{2}-\d{4}\b|\b\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b|\b(?:student|learner|roster)[\s_-]*(?:name|number|id|#|:)/i.test(text)) return false;
  const tokens = words(text);
  for (const index of indexes) {
    for (const [length,phrases] of index) {
      for (let i = 0; i + length <= tokens.length; i++) {
        if (phrases.has(tokens.slice(i,i+length).join(' '))) return false;
      }
    }
  }
  return true;
}

export function growthGoal(skill,score,target) {
  if (score < target) return 'Model one problem on ' + skill + ', then ask the student to try two independently. Recheck their SmartScore on the next practice session against the target of ' + target + '.';
  return 'Give a new problem on ' + skill + ' and ask the student to explain their method. Check whether they can use it in a different context.';
}

export function buildClassGrowthReview({ixl,map,roster,scope,overrides = {}}) {
  const {classLabel,grade,subject,dateFrom,dateTo,target,mapAssessment} = scope;
  if (roster.length > 500) throw new Error('Choose a Lulia class with up to 500 students for one report.');
  if (!grade || !subject || !validReportPeriod(dateFrom,dateTo) || !Number.isInteger(target) || target < 0 || target > 100) {
    throw new Error('Choose the grade, subject, dates and a SmartScore target from 0 to 100.');
  }
  for (const [choices,value] of [[ixl.classes,classLabel],[ixl.grades,grade],[ixl.subjects,subject]]) {
    if (choices.length && !choices.includes(value)) throw new Error('Choose a class, grade and subject included in the IXL export.');
  }
  const inScope = ixl.records.filter(row => row.classLabel === classLabel &&
    (!ixl.grades.length || row.grade === grade) && (!ixl.subjects.length || row.subject === subject));
  const ixlPeople = learnersInClass({...ixl,records:inScope},classLabel);
  const ixlResult = matchSource('ixl',ixlPeople,roster,overrides);
  let mapPeople = [], assessment;
  if (map) {
    assessment = map.assessments.find(a => a.key === mapAssessment);
    if (!assessment) throw new Error('Choose one MAP assessment and term.');
    const discipline = assessment.discipline || assessment.subject;
    if (!comparableSubjects(discipline,subject)) throw new Error('Choose a MAP assessment for the same subject as the IXL Score Grid.');
    mapPeople = learnersInClass({provider:'map',records:map.records.filter(r => r.assessment === mapAssessment)},'');
  }
  const mapResult = matchSource('map',mapPeople,roster,overrides);
  const matchedIxl = new Map(ixlResult.matches.filter(m => m.student_id).map(m => [m.student_id,m.person]));
  const matchedMap = new Map(mapResult.matches.filter(m => m.student_id).map(m => [m.student_id,m.person]));
  const totals = new Map();
  const indexes = [ixl.privateLabels,map?.privateLabels,indexLabels(roster.map(s => s.display_name))].filter(Boolean);
  const allowsInstruction = (text,maxLength = 350) => isInstructionalLabel(text,maxLength,indexes);
  if (![[grade,32],[subject,80],[assessment?.term,80],[assessment?.test,180],[assessment?.subject,80]]
    .every(([label,limit]) => !label || allowsInstruction(label,limit))) {
    throw new Error('Use grade, subject and assessment headings without student names or identifiers.');
  }
  const usableSkills = new Map();
  let omittedScores = 0;
  const students = roster.map(({student_id}) => {
    const source = matchedIxl.get(student_id);
    const rows = (source?.records || []).filter(r => !ixl.dated || !r.date || (r.date >= dateFrom && r.date <= dateTo));
    const ranked = practiceForLearner({records:rows.map(r => ({...r,skill:r.itemTitle})),ambiguous:false},ixl.dated,target);
    const {rit,map_date,ambiguous} = latestRit(matchedMap.get(student_id));
    omittedScores += ranked.ambiguous + ranked.invalidDate + ambiguous;
    const ixlItems = [];
    for (const {item,score,date} of ranked.items) {
      if (!usableSkills.has(item)) usableSkills.set(item,allowsInstruction(item,180));
      if (usableSkills.get(item)) ixlItems.push({skill:item,score,date});
      else omittedScores++;
    }
    for (const {skill,score} of ixlItems) {
      if (!totals.has(skill)) totals.set(skill,{skill,scored:0,below:0});
      const total = totals.get(skill);
      total.scored++;
      if (score < target) total.below++;
    }
    const first = ixlItems[0];
    const status = first ? 'reviewed' : source ? 'unscored' : 'unmatched';
    const goal = first ? growthGoal(first.skill,first.score,target) : null;
    return {student_id,status,skill:first?.skill ?? null,score:first?.score ?? null,goal,rit,map_date,ixlItems};
  });
  const skills = [...totals.values()].sort((a,b) => b.below - a.below || a.skill.localeCompare(b.skill));
  if (skills.length > 2000) throw new Error('Choose a narrower IXL export with up to 2,000 scored skills.');
  const matches = [...ixlResult.matches,...mapResult.matches].map(({person,...match}) => {
    const row = person.records[0];
    const sourceId = !match.student_id && row.stableId ? row.student : '';
    return {...match,sourceId};
  });
  return {students,skills,matches,omittedScores,allowsInstruction,conflicts:ixlResult.conflicts + mapResult.conflicts};
}
