// Fictional examples for the practice area. These never use a teacher’s classes.
export const demoGroups = [
  {
    name: 'Create teaching materials',
    items: [
      ['video', 'Video quiz', 'video-camera.png'],
      ['reading', 'Article or PDF', 'document.png'],
      ['lesson', 'Textbook lesson', 'book.png'],
    ],
  },
  {
    name: 'Work with scores',
    items: [
      ['scores', 'Import scores', 'report.png'],
      ['reteach', 'Reteach a skill', 'reteach.svg'],
      ['optionc', 'OptionC grades', 'clipboard.png'],
    ],
  },
];

export const clips = [
  {
    title: 'Inside a plant cell',
    detail: 'A microscope reveals green chloroplasts and a rigid wall around each leaf cell.',
    questions: [
      ['Which structures appear green?', 'The chloroplasts.'],
      ['What gives the cell its firm outline?', 'The cell wall.'],
    ],
  },
  {
    title: 'Cells working together',
    detail: 'A layer of skin cells forms a barrier. Together, these cells make a tissue.',
    questions: [
      ['How do the skin cells protect the body?', 'They form a barrier.'],
      ['What do cells working together make?', 'A tissue.'],
    ],
  },
];

export const passages = [
  {
    text: 'Roots take in water from the soil. The stem carries it to the leaves.',
    question: ['How does water reach a leaf?', 'It enters the roots and travels up the stem.'],
  },
  {
    text: 'Water vapor escapes through tiny openings in leaves. We call this transpiration.',
    question: ['What happens during transpiration?', 'Water vapor leaves through tiny openings in the leaves.'],
  },
];

export const lessons = [
  {
    title: 'HMH Ed · How plants survive',
    detail: 'Explain why roots matter to a plant.',
    question: ['A plant has damaged roots. How might its leaves change?', 'They could wilt because less water reaches them.'],
  },
  {
    title: 'Another textbook · Light and growth',
    detail: 'Predict how a seedling responds to light.',
    question: ['What might a seedling do beside a window?', 'Grow toward the light.'],
  },
];

export const assignments = ['Plant systems quiz', 'Water cycle quiz'];
export const classes = ['Grade 6 Science', 'Grade 6 Math'];
export const report = [
  { student: 'Ari', scores: [9, 7] },
  { student: 'Sam', scores: [0, 6] },
  { student: 'Lee', scores: [null, 10] },
  { student: 'Kit', scores: [8, null] },
];

export function reviewReport(assignment, classroom) {
  return report.map(({ student, scores }) => {
    const score = scores[assignment];
    const reason = score === null ? 'Blank' : classroom !== classes[0] || student === 'Kit' ? 'No match' : '';
    return { student, score, reason };
  });
}

export const supportScores = [['Ari', 70], ['Sam', 50], ['Lee', null], ['Kit', 85]];

export function supportGroup(cutoff) {
  return supportScores.filter(([, score]) => score !== null && score < cutoff).map(([name]) => name);
}

export const skills = [
  {
    name: 'Compare fractions',
    example: 'With equal denominators, compare the numerators. For example, 3/8 is greater than 2/8.',
    question: ['Which is greater, 4/7 or 6/7?', '6/7 because 6 is greater than 4.'],
  },
  {
    name: 'Find equivalent fractions',
    example: 'Multiply the top and bottom by the same number. For example, 2/3 becomes 4/6.',
    question: ['Write 3/4 in eighths.', '6/8. Multiply both 3 and 4 by 2.'],
  },
];

export const fillRows = [
  { student: 'Ari', current: null, proposed: 9 },
  { student: 'Sam', current: 8, proposed: 0 },
  { student: 'Lee', current: 7, proposed: 9 },
  { student: 'Kit', current: 'M', proposed: 8, reason: 'Missing flag' },
  { student: 'Jo', current: 6, proposed: 6, reason: 'Same score' },
];

export const initialFill = fillRows.filter(row => row.current === null && !row.reason).map(row => row.student);

export function previewFill({ total, classConfirmed, assignmentConfirmed, selected }) {
  if (total !== 10 || !classConfirmed || !assignmentConfirmed) return [];
  return fillRows.filter(row => !row.reason && selected.includes(row.student));
}
