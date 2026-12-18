// Used only inside Reader's isolated world. Read possible scores locally, never
// names or whole rows, when looking for an assignment. The worker still runs
// mapScoreTable on the teacher's selection before allowing a handoff.
export function recognizeScores({ headers, indexes, caption = '', resultsPage = false }, read) {
  const name = /^(?:(?:students?|learners?|pupils?|participants?)(?:['’]s)?(?: (?:full )?names?)?|(?:full )?names?)(?: \((?:last,? first|first,? last)\))?$/i;
  const names = indexes.filter(i => name.test(headers[i]));
  const student = names.length === 1 ? names[0] : null;

  const identity = /\b(?:name|id|username|e-?mail|dob|birth|birthday|age|gender|phone|address|parent|guardian|contact|locker|home\s?room|school|teacher|enrollment|class(?:room)?|section|period|grade level|student number)\b/i;
  const other = /^(?:number|student #|#|points possible|max(?:imum)? points)$/i;
  const metadata = /\b(?:notes?|comments?|feedback|attempts?|duration|minutes?|time|date|count|status|rank|progress|complet(?:e|ed|ion)|attendance|absences?|last login)\b/i;
  const grade = /\b(?:scores?|grades?|points?|pts?|percent(?:age)?|quiz|test|exam|assessment|assignment|homework|practice|worksheet|exit ticket)\b|%/i;
  const generic = /^(?:(?:total|final|overall|assignment|student|percent(?:age)?) )?(?:scores?|grades?|points?(?: earned)?|pts?|percent(?:age)?|results?|report|%)$/i;
  const number = String.raw`\d{1,6}(?:\.\d{1,6})?`;
  // Keep accepted numeric formats aligned with scoreTableImport.mjs. A date
  // like "Quiz 5/8" supplies no evidence of points possible.
  const score = new RegExp('^\\+?' + number + '\\s*(?:(%)|(?:/|\\b(?:out of|of)\\s+)\\s*(' + number + '))?\\s*((?:pts?|points?)\\.?)?$', 'i');
  const possible = /(?:^|\s|\()(?:\/\s*|out of\s+)(\d+(?:\.\d+)?)\s*(?:pts?|points?)?\)?$|(?:^|\s|\()(\d+(?:\.\d+)?)\s*(?:pts?|points?)\.?(?: possible)?\)?$/i;
  const percentage = /\s*\(?(?:%|\bpercent(?:age)?)\)?$/i;

  // Toolbar classification is header-only. Only expose eligible column
  // positions so the caller can check an otherwise ambiguous subject heading.
  const possibleScores = student === null ? [] : indexes.filter(i => i !== student && headers[i]
    && !identity.test(headers[i]) && !other.test(headers[i]) && !metadata.test(headers[i]));
  const likelyReport = possibleScores.some(i => grade.test(headers[i]) || possible.test(headers[i]));
  if (!read) return { student, likelyReport, possibleScores };

  function describe(index, values = read(index)) {
    const heading = headers[index];
    const limit = possible.exec(heading);
    const maxima = new Set();
    if (limit) maxima.add(Number(limit[1] || limit[2]));
    let percent = percentage.test(heading) || /^percent(?:age)? (?:score|grade)$/i.test(heading);
    let points = !!limit || /\b(?:points?|pts?)\b/i.test(heading);
    const labeled = percent || points;
    let numeric = 0;
    let unknown = 0;
    let bare = false;
    for (const value of values) {
      const match = score.exec(value);
      if (!match) {
        if (value && !/^(?:excused|exempt|excluded|missing|absent|n\/a|[-–—])$/i.test(value)) unknown++;
        continue;
      }
      numeric++;
      if (match[1]) percent = true;
      if (match[2]) maxima.add(Number(match[2]));
      if (match[2] || match[3]) points = true;
      if (!match[1] && !match[2] && !match[3]) bare = true;
    }
    const [max] = maxima;
    const conflict = (points && percent) || maxima.size > 1 || max <= 0 || max > 1000;
    const uncertain = conflict || (bare && !labeled);
    const mode = uncertain ? '' : percent ? 'percent' : points ? 'points' : '';
    const maximum = !conflict && max ? String(max) : '';
    const label = heading.replace(possible, '').replace(percentage, '').trim();
    const title = label && !generic.test(label) ? label : generic.test(caption) ? '' : caption;
    const subject = resultsPage && !unknown && /\p{L}/u.test(heading);
    const clear = numeric > unknown && (points || percent || grade.test(heading) || subject);
    return { index, title, mode, maximum, conflict, numeric, clear };
  }

  const assignments = possibleScores
    .map(i => describe(i))
    .filter(item => item.numeric);
  const only = assignments.length === 1 && assignments[0].clear ? assignments[0].index : null;
  return { student, score: only, assignments, describe };
}
