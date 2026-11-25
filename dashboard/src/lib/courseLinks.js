// Matching Google Classroom courses to Lulia classes, without a model: a course
// name such as "6th Math" or "Grade 5 Science — Period 2" names a grade and a
// subject, and a Lulia class has both. Used by Settings → Google → Link courses.

export const NEW_CLASS = 'new';

// The class form's choices (ClassFormModal uses the same lists).
export const CLASS_GRADES = ['K', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12'];
export const CLASS_SUBJECTS = ['Mathematics', 'Science', 'English Language Arts', 'Social Studies', 'History', 'Art', 'Music', 'PE', 'World Languages', 'CTE / Electives', 'Other'];

const SUBJECTS = [
  ['Mathematics', /\b(math|maths|mathematics|algebra|geometry|calculus|pre-?calc\w*|pre-?algebra|statistics|trig\w*|arithmetic)\b/i],
  ['Science', /\b(science|sci|biology|bio|chemistry|chem|physics|earth|stem|anatomy|environmental)\b/i],
  ['English Language Arts', /\b(ela|english|reading|writing|language arts|literacy|literature|lit|phonics|spelling|grammar)\b/i],
  ['History', /\b(history)\b/i],
  ['Social Studies', /\b(social studies|socials?|civics|geography|government|economics)\b/i],
  ['Art', /\b(art|arts|drawing|painting)\b/i],
  ['Music', /\b(music|band|choir|orchestra)\b/i],
  ['PE', /\b(pe|p\.e\.|physical education|gym|health)\b/i],
  ['World Languages', /\b(spanish|french|german|latin|chinese|mandarin|japanese|italian|world languages?)\b/i],
];

const ORDINALS = { first: '1', second: '2', third: '3', fourth: '4', fifth: '5', sixth: '6', seventh: '7', eighth: '8', ninth: '9', tenth: '10', eleventh: '11', twelfth: '12' };

/** The grade a course or class name states ('K', '1'..'12'), or ''. */
export function gradeFrom(text = '') {
  const value = String(text);
  if (/\b(kindergarten|kinder|kdg)\b/i.test(value) || /\bK\b/.test(value)) return 'K';
  const patterns = [
    /\bgrade\s*(\d{1,2})\b/i,
    /\bgr\.?\s*(\d{1,2})\b/i,
    /\b(\d{1,2})(?:st|nd|rd|th)\b/i,
    /^\s*(\d{1,2})(?=$|[\s\-–—:])/,
  ];
  for (const pattern of patterns) {
    const found = value.match(pattern);
    const grade = found && Number.parseInt(found[1], 10);
    if (grade >= 1 && grade <= 12) return String(grade);
  }
  const word = value.match(/\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth)\b/i);
  return word ? ORDINALS[word[1].toLowerCase()] : '';
}

/** The class-form subject a course or class name states, or ''. */
export function subjectFrom(text = '') {
  return SUBJECTS.find(([, pattern]) => pattern.test(String(text)))?.[0] ?? '';
}

// Subjects that count as the same for matching: "Math" and "Mathematics", "ELA"
// and "English Language Arts", "History" and "Social Studies".
function family(subject = '') {
  const named = subjectFrom(subject) || String(subject).trim();
  return named === 'History' ? 'Social Studies' : named.toLowerCase();
}

const normal = (text = '') => String(text).toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();

export function courseTitle(course) {
  return course.section ? `${course.name} — ${course.section}` : course.name;
}

/** The Lulia class a course most likely belongs to, or null. */
export function matchClass(course, classes) {
  const named = classes.find(item => normal(item.name) === normal(course.name));
  if (named) return named;
  const text = `${course.name} ${course.section || ''}`;
  const grade = gradeFrom(text);
  const subject = family(subjectFrom(text));
  if (!grade || !subject) return null;
  return classes.find(item => classGrade(item) === grade && family(item.subject) === subject) ?? null;
}

/** A Lulia class's grade as 'K' or '1'..'12', however it was typed. */
export function classGrade(item) {
  return gradeFrom(String(item?.grade_level ?? '')) || String(item?.grade_level ?? '');
}

/** A note when a linked class is for another grade than the course names. */
export function gradeWarning(course, item) {
  const grade = gradeFrom(`${course.name} ${course.section || ''}`);
  const linked = classGrade(item);
  if (!grade || !linked || grade === linked) return '';
  return `${course.name} looks like grade ${grade}, and ${item.name} is grade ${linked}.`;
}

/** A new Lulia class for a course: its name, and the grade and subject its name states. */
export function newClassFor(course) {
  const text = `${course.name} ${course.section || ''}`;
  return { name: course.name.slice(0, 200), grade_level: gradeFrom(text), subject: subjectFrom(text) };
}

/**
 * The starting choice for each course: the classes it is linked to already,
 * else the class its name matches, else a new class when its name gives a grade
 * and a subject, else nothing. Each row is {course, classIds: [...], draft}.
 */
export function initialRows(courses, classes, sources = []) {
  return courses.map(course => {
    const linked = sources
      .filter(source => source.provider === 'classroom' && source.external_id === course.id)
      .map(source => source.class_id)
      .filter(id => classes.some(item => item.class_id === id));
    const draft = newClassFor(course);
    if (linked.length) return { course, classIds: [...new Set(linked)], draft };
    const match = matchClass(course, classes);
    if (match) return { course, classIds: [match.class_id], draft };
    return { course, classIds: draft.grade_level && draft.subject ? [NEW_CLASS] : [], draft };
  });
}

/**
 * The new classes a save would make, one per distinct name, grade and subject,
 * so two sections of "6th Math" share one new class. Each has the rows it serves.
 */
export function newClassesFor(rows) {
  const made = new Map();
  for (const row of rows) {
    if (!row.classIds.includes(NEW_CLASS)) continue;
    const key = [normal(row.draft.name), row.draft.grade_level, row.draft.subject].join('|');
    if (!made.has(key)) made.set(key, { ...row.draft, courseIds: [] });
    made.get(key).courseIds.push(row.course.id);
  }
  return [...made.values()];
}

/** What a row still needs before it can be saved, or ''. */
export function rowProblem(row) {
  if (!row.classIds.includes(NEW_CLASS)) return '';
  if (!row.draft.name.trim()) return 'Name the new class.';
  if (!row.draft.grade_level || !row.draft.subject) return 'Choose a grade and subject for the new class.';
  return '';
}

/** The request body for PUT /classroom/links, once new classes have their ids. */
export function linksBody(rows, createdIds = new Map()) {
  return {
    links: rows.map(row => ({
      course_id: row.course.id,
      class_ids: [...new Set(row.classIds.flatMap(id => (id === NEW_CLASS ? [createdIds.get(row.course.id)] : [id])).filter(Boolean))],
    })),
  };
}

/** The school year a new class belongs to, e.g. "2026-2027" from August onwards. */
export function schoolYear(today = new Date()) {
  const year = today.getFullYear();
  return today.getMonth() >= 6 ? `${year}-${year + 1}` : `${year - 1}-${year}`;
}
