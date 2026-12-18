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
    case 'moodle': {
      const { questions, points, directions, blocked } = review?.moodle || {};
      if (blocked || !Number.isInteger(questions) || questions < 1 || !Number.isInteger(points) || points < questions) {
        return { blocked: true, detail: blocked || 'Reopen the quiz to check the Moodle export.' };
      }
      const count = `${questions} ${questions === 1 ? 'question' : 'questions'}, ${points} ${points === 1 ? 'point' : 'points'}.`;
      const intro = directions ? ' Add the ungraded directions first and keep question order fixed.' : '';
      return { blocked: false, detail: `${count} Import into a private question bank.${intro} Check the key before sharing.` };
    }
    case 'qti':
      return { detail: review?.qti?.blocked || 'Text only, one correct choice and whole points. Check the key after importing to a private course.',
        blocked: Boolean(review?.qti?.blocked) };
    default:
      return {};
  }
}
