// Only the extension reconciles named OptionC rows with reviewed Lulia submissions.
const normalized = value => String(value ?? '').normalize('NFKC').trim().replace(/\s+/g, ' ').toLowerCase();

function nameKey(value) {
  const parts = normalized(value).split(',');
  return parts.length === 2 ? (parts[1].trim() + ' ' + parts[0].trim()) : parts[0];
}

export function gradePreview(source, destination) {
  const sourceCounts = new Map(), targets = new Map();
  for (const row of source.rows) {
    const key = nameKey(row.name);
    sourceCounts.set(key, 1 + (sourceCounts.get(key) || 0));
  }
  for (const row of destination.rows) {
    const key = nameKey(row.name);
    targets.set(key, [...(targets.get(key) || []), row]);
  }
  return source.rows.map(row => {
    const key = nameKey(row.name);
    const same = targets.get(key) || [];
    const entry = {studentId:row.studentId, name:row.name, earned:row.earned, possible:row.possible};
    const skip = reason => ({...entry, action:'skip', reason});
    if (row.earned == null || row.possible == null) return skip('No approved score');
    if (!Number.isFinite(row.earned) || row.earned < 0 || row.earned > row.possible || !Number.isFinite(row.possible) || row.possible <= 0 ||
        row.possible !== destination.points) return skip('Different possible points');
    if (!key || same.length !== 1 || sourceCounts.get(key) !== 1) return skip('Match this student manually');
    const target = same[0];
    if (!target.editable) return skip('Locked or flagged in OptionC');
    const before = String(target.before ?? '').trim();
    if (before !== '' && !/^\d+(?:\.\d+)?$/.test(before)) return skip('Special grade in OptionC');
    return {...entry, targetName:target.name, before, action:before === '' ? 'enter' :
      Number(before) === row.earned ? 'unchanged' : 'replace'};
  });
}
