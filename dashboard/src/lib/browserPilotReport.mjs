export function formatGenerationTime(seconds) {
  if (!Number.isInteger(seconds) || seconds < 0) return '—';
  const minutes = Math.floor(seconds / 60);
  return minutes ? minutes + 'm ' + seconds % 60 + 's' : seconds + 's';
}

export function summarizeTasks(rows) {
  const completed = rows.filter(row => row.outcome === 'completed');
  const fullyPriced = rows.every(row => row.metered_usd != null);
  const actual = completed.filter(row => row.actual_usd != null);
  const sum = (entries,field) => entries.reduce((n,row) => n + Number(row[field]),0);
  return {
    completed:completed.length, teachers:new Set(rows.map(row => row.teacher_id)).size,
    calls:sum(rows,'calls'), credits:sum(rows,'credits_used'), projectedCredits:sum(rows,'projected_credits'),
    reconciled:actual.length,
    metered:completed.length && fullyPriced ? sum(rows,'metered_usd') / completed.length : null,
    actual:completed.length && actual.length === completed.length ? sum(actual,'actual_usd') / completed.length : null,
  };
}

export function taskCSV(rows) {
  if (!rows.length) return '';
  const keys = Object.keys(rows[0]);
  const quote = value => '"' + String(value ?? '').replaceAll('"','""') + '"';
  return [keys,...rows.map(row => keys.map(key => row[key]))].map(line => line.map(quote).join(',')).join('\r\n');
}
