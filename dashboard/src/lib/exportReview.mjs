// Filenames never depend on a title, provider response or student data.
export const instructorFiles = {
  qti: { file: 'Lulia-quiz-instructor.zip',
    message: 'This ZIP includes answers. Import it into a private Canvas course and check the key before sharing.' },
  moodle: { file: 'Lulia-moodle-instructor.xml',
    message: 'This XML contains answers. In a private Moodle question bank, choose Import and select Moodle XML. Add the questions to a quiz. Set the quiz timer separately in Moodle. Verify the key and points before sharing. After correcting a grade, recheck visibility for the whole quiz.' },
  schoology: { file: 'Lulia-schoology-instructor.imscc',
    message: 'Keep the cartridge private. In Schoology Personal Resources, import it as Common Cartridge 1.3 in a new private collection. Check the choices, directions, answers and scores. Leave the quiz unpublished.' },
  teams: { file: 'Lulia-teams-instructor.zip',
    message: 'Unzip privately. In Microsoft Forms, use Quick Import and choose only Import into Forms.docx as a quiz. Review every item. Enter answers and points from the private checklist. Then select the reviewed quiz in Teams Assignments.' },
};

// The server counts questions from the very plan used to create the Form.
// Never infer points, eligibility or answer keys from the teacher preview.
export function formGuidance(form) {
  if (form?.blocked) return form.blocked;
  const counted = [form?.graded, form?.manual, form?.points].every(Number.isInteger);
  const score = counted
    ? `${form.points} ${form.points === 1 ? 'point' : 'points'}. ${form.graded} auto-graded, ${form.manual} for you to grade.`
    : 'Use whole points. Review written answers yourself.';
  const art = form?.pictures > 0 ? ' Missing images keep it unpublished.' : '';
  return `${score} Publishes in Forms when ready.${art}`;
}

export function destinationReview(kind, { variant = 'student', keyTerms = false, review, guide = false } = {}) {
  const teacher = variant === 'teacher';
  const sheet = teacher
    ? (keyTerms ? 'Teacher copy.' : 'Includes the answer key. Keep this copy private.')
    : 'Student copy.';
  const deck = teacher ? 'Includes teacher notes and any answers.' : 'No teacher notes or answer key.';
  switch (kind) {
    case 'doc':
    case 'docx':
      return { detail: `${sheet} Editable text. Drawings stay as images.${kind === 'doc' ? ' Check page breaks in Docs.' : ''}` };
    case 'pptx-edit':
      return { detail: `${deck} Edit slide text. Drawings stay as images.` };
    case 'pptx-look':
      return { detail: `${deck} Each slide is a single image with fixed text.` };
    case 'slides':
      return { detail: guide ? 'Board pictures with teaching notes. Keep these slides private.'
        : `${deck} Editable text. Check spacing after conversion.` };
    case 'student-slides-pptx':
    case 'student_slides':
      return { detail: 'Students type answers. No key or automatic grading. Check drawing tasks first.' };
    case 'form':
      return { detail: formGuidance(review?.form), blocked: Boolean(review?.form?.blocked) };
    case 'schoology':
    case 'teams':
    case 'moodle': {
      const { questions, points, directions, blocked } = review?.[kind] || {};
      if (blocked || !Number.isInteger(questions) || questions < 1 || questions > 100 ||
          !Number.isInteger(points) || points < questions || (kind === 'schoology' && points !== questions)) {
        return { blocked: true, detail: blocked || 'Reopen the quiz to check this export.' };
      }
      const count = `${questions} ${questions === 1 ? 'question' : 'questions'}, ${points} ${points === 1 ? 'point' : 'points'}.`;
      if (kind === 'schoology') {
        return { blocked: false, detail: count + ' One point each. Import into private Resources and check the key and directions.' };
      }
      if (kind === 'teams') {
        return { blocked: false, detail: count + ' Import the Word file into Microsoft Forms. Set answers and points yourself before using Teams.' };
      }
      const intro = directions ? ' Add the ungraded directions first and keep question order fixed.' : '';
      return { blocked: false, detail: `${count} Import into a private question bank.${intro} Set the quiz timer separately in Moodle. Check the key before sharing. Recheck grade visibility after corrections.` };
    }
    case 'qti':
      return { detail: review?.qti?.blocked || 'Text only, one correct choice and whole points. Check the key after importing to a private course.',
        blocked: Boolean(review?.qti?.blocked) };
    default:
      return {};
  }
}
