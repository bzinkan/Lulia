import { interventionHref } from './makeChoices.mjs';

// Only server-selected aggregate facts belong in a follow-up explanation.
export function evidenceMessage(gap) {
  const q = Number.isSafeInteger(gap?.n) && gap.n > 0 ? `Question ${gap.n}` : 'This question';
  switch (gap?.reason) {
    case 'too_few': {
      const { marked, required } = gap;
      if (!Number.isSafeInteger(marked) || !Number.isSafeInteger(required)
          || marked < 0 || marked >= required) return 'Review the approved papers for this skill.';
      const left = required - marked;
      return `${q} has scores on ${marked} of ${required} required papers. Check ${left} more ${left === 1 ? 'paper' : 'papers'}.`;
    }
    case 'one_question': return 'Check a second question on the same skill and standard.';
    case 'missing_key': return `${q} has no answer key to verify. Review the scoring criteria.`;
    case 'unverified_key': return `${q} has scores without a saved answer key. Check them against the current key.`;
    case 'old_key': return `${q} has scores from an earlier answer key. Recheck those papers.`;
    case 'different_points': return `${q} has scores with a different point value. Check the maximum points.`;
    case 'duplicate': return `${q} has more than one score on the same paper. Check the recorded marks.`;
    case 'no_marks': return 'Review and approve papers with question scores.';
    case 'no_original': return 'Check that the original question still has approved scores and a skill or standard.';
    case 'skill_mismatch': return 'Check that the scored questions match the original skill and standard.';
    default: return 'Review the approved papers for this skill.';
  }
}

export function skillAdvice(skill) {
  if (skill.evidence_gaps?.length) return skill.evidence_gaps.map(evidenceMessage).join(' ');
  if (skill.old_key) return 'Some papers use an earlier answer key. Review those scores before choosing practice.';
  if (skill.limited) return skill.questions.length === 1
    ? 'Only one question checked this skill. Try a second example before drawing a conclusion.'
    : 'Only a few papers have scores for this skill. Check more work before deciding what to reteach.';
  if (skill.needs_look) return 'Review the missed questions together, then check the skill with a new example.';
  if (skill.follow_up) return 'The class earned most of the points. Look at the repeated errors before moving on.';
  return 'Try the skill in a new situation to see whether students can apply it independently.';
}

// Create rechecks this exact question. No skill wording, marks or answers travel in the address.
export function skillActions(classId, assignmentId, skill) {
  const number = skill.follow_up;
  if (skill.old_key || !number || !skill.questions.includes(number)) return [];
  return [['worksheet', 'Guided practice'], ['exit_ticket', 'Reassess with an exit ticket']]
    .map(([kind, label]) => ({ label, href: interventionHref(classId, assignmentId, number, kind) }))
    .filter(action => action.href);
}
