import { scopedInsight } from './gradingInsight.mjs';

// The server makes the decision from approved, effective marks. Never promote a
// one-question practice link into a recommendation for the whole class.
export function planningChoices(data) {
  return (data?.skills || []).filter(skill => skill.planning_evidence && skill.needs_look
    && !skill.limited && !skill.old_key && !skill.evidence_gaps?.length && skill.questions.length >= 2
    && skill.questions.includes(skill.follow_up));
}

// The server decides whether evidence is current and comparable. Show only
// complete summaries, and never assume the two assessments had the same roster.
export function responseComparison(result) {
  if (result?.gaps?.length) return null;
  const rows = [result?.before, result?.after];
  if (!rows.every(row => row && !row.old_key
    && [row.marked, row.full_credit, row.papers, row.questions].every(Number.isSafeInteger)
    && row.questions >= 2 && row.papers >= 5 && row.full_credit >= 0 && row.full_credit <= row.marked
    && row.marked >= Math.max(row.papers, 5 * row.questions) && row.marked <= row.papers * row.questions)) {
    return null;
  }
  const both = result.complete_on_both;
  if (both !== undefined && (!Number.isSafeInteger(both) || both < 0
      || rows.some(row => both > row.papers || both * row.questions + (row.papers - both) > row.marked))) return null;
  return rows.map(row => ({ ...row, percent: Math.round(100 * row.full_credit / row.marked) }));
}

export function tomorrowPreview(data, skill, response) {
  const insight = scopedInsight(response, data.class_id, data.assignment_id);
  if (!planningChoices(data).includes(skill) || !insight || skill.follow_up !== insight.question_number
      || insight.planning_evidence !== skill.planning_evidence || !insight.planning_focus?.trim()) return null;
  // The server strips identifiers from this authored skill. No student writing,
  // marks, predicted misconceptions, teacher labels or question text in the note.
  const focus = insight.planning_focus.trim();
  const steps = [
    ['3 min', 'Model a fresh example. Pause before the key step and ask what to do next.'],
    ['6 min', 'Try a second example in pairs. One partner explains the reasoning and the other checks it. Switch roles.'],
    ['3 min', 'Give an independent exit ticket with a new example. Ask for a reason, then review the work before moving on.'],
  ];
  const note = [`Tomorrow, revisit “${focus}” for 12 minutes.`, ...steps.map(step => step.join(' · '))].join('\n');
  return { focus, steps, note };
}
