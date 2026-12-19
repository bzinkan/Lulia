// Never accept returned URLs, suggested names or raw server error text for a private download.
export function packEndpoint(planId, classId, audience, revision) {
  if (!planId || !classId) throw new Error('Select the class and its plan first.');
  const query = new URLSearchParams({ class_id: classId });
  const path = '/api/v1/next-week/' + encodeURIComponent(planId) + '/downloads';
  if (audience == null) return path + '?' + query;
  if (!['class', 'teacher'].includes(audience) || !/^[a-f0-9]{64}$/.test(revision)) {
    throw new Error('Refresh the file list.');
  }
  query.set('revision', revision);
  return path + '/' + audience + '.zip?' + query;
}

export function packName(audience, week) {
  if (!['class', 'teacher'].includes(audience)) throw new Error('Select a download.');
  const tag = /^\d{4}-\d{2}-\d{2}$/.test(week) ? week + '-' : '';
  return 'lulia-' + tag + (audience === 'teacher' ? 'private-teacher-kit' : 'class-files') + '.zip';
}

function count(value, one, many) {
  return value > 0 ? value + ' ' + (value === 1 ? one : many || one + 's') : '';
}

export function packContents(info) {
  return {
    class: [count(info.handouts, 'PDF'), count(info.teaching_slides, 'teaching deck'),
      count(info.response_slides, 'student response deck')].filter(Boolean).join(' · '),
    teacher: [info.class_files && 'Class files', 'Editable plan', count(info.guides, 'guide'),
      count(info.keys, 'key or filled copy', 'keys or filled copies'),
      count(info.support_copies, 'separate support copy', 'separate support copies')].filter(Boolean).join(' · '),
  };
}

// Keep the exact server label as the cue key. Only split known weekday prefixes.
export function packReviewDays(info) {
  const groups = new Map();
  for (const label of new Set(info.review_materials || [])) {
    if (typeof label !== 'string' || !label.trim()) continue;
    const match = /^(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) · (.+)$/.exec(label);
    const day = match?.[1] || 'Other materials';
    if (!groups.has(day)) groups.set(day, []);
    const cue = Object.hasOwn(info.review_cues || {}, label) ? info.review_cues[label] : null;
    groups.get(day).push({ label, name: match?.[2] || label, cue: typeof cue === 'string' ? cue : '' });
  }
  return Array.from(groups, ([day, items]) => ({ day, items }));
}

export function packError(error) {
  if (error?.status === 429) return 'Several files are being prepared. Please try again shortly.';
  if (error?.status === 409) {
    try {
      const body = JSON.parse(error.message.replace(/^API 409: /, ''));
      if (typeof body.message === 'string' && body.message) return body.message;
    } catch { /* show a local message instead */ }
  }
  if (error?.status === 404) return 'This plan is unavailable in the selected class.';
  return 'The download could not be prepared. Check your connection and try again.';
}
