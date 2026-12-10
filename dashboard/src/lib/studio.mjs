/** Account preference controls the workspace. A material can target a different grade. */
export function workspaceHome(teacher) {
  return teacher?.workspace_environment === 'high_school' ? '/studio' : '/dashboard';
}

export function workspaceClasses(rows, environment) {
  return environment === 'high_school' ? rows.filter(row => row.course_id) : rows;
}

/** High-school class records can carry imported labels such as “9th Grade”. */
export function studioGrade(value) {
  const match = String(value ?? '').trim().match(/^(?:grade\s*)?(9|10|11|12)(?:st|nd|rd|th)?(?:\s*grade)?$/i);
  return match?.[1] || '';
}

export function studioCourses(rows) {
  const courses = new Map();
  for (const row of rows) {
    if (!row.course_id) continue;
    if (!courses.has(row.course_id)) {
      courses.set(row.course_id, { id: row.course_id, name: row.course_name, subject: row.course_subject || row.subject, sections: [] });
    }
    courses.get(row.course_id).sections.push(row);
  }
  for (const course of courses.values()) {
    course.sections.sort((a, b) => a.period.localeCompare(b.period, undefined, { numeric: true }));
  }
  return [...courses.values()].sort((a, b) => a.name.localeCompare(b.name));
}

export function studioMaterialLabel(kind, fallback, templateId) {
  if (templateId === 'lab_activity') return 'Lab';
  if (kind === 'worksheet') return 'Problem set';
  if (kind === 'warm_up') return 'Bell ringer';
  return fallback;
}

export function courseSetupPayload(courses) {
  const clean = value => String(value || '').trim().replace(/\s+/g, ' ');
  return courses.map(({ name, subject, sections }) => ({
    name: clean(name), subject,
    sections: sections.map(({ period, grade_level, class_id }) => ({
      period: clean(period), grade_level,
      ...(class_id ? { class_id } : {}),
    })),
  }));
}

export function setupProblem(courses) {
  const names = new Set();
  const linked = new Set();
  for (const course of courseSetupPayload(courses)) {
    if (!course.name) return 'Enter a course name.';
    const key = course.name.toLowerCase();
    if (names.has(key)) return 'Add each course once, with its periods underneath.';
    names.add(key);
    const periods = new Set();
    for (const section of course.sections) {
      if (!section.period) return 'Enter a name for every period or section.';
      const period = section.period.toLowerCase();
      if (periods.has(period)) return 'Use a different name for each period of the same course.';
      periods.add(period);
      if (section.class_id && linked.has(section.class_id)) return 'An existing class can be linked to one period.';
      if (section.class_id) linked.add(section.class_id);
    }
  }
  return '';
}
