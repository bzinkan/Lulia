'use client';
import { useEffect, useState } from 'react';

export default function WritingScores({ grade, busy, onSave }) {
  const [scores, setScores] = useState(grade.criterion_scores || {});
  useEffect(() => setScores(grade.criterion_scores || {}), [grade]);
  const rubric = grade.analytic_rubric;
  const complete = rubric.criteria.every((row) => Number.isInteger(scores[row.id]));
  const total = rubric.criteria.reduce((sum, row) => sum + (scores[row.id] ?? 0), 0);
  return (
    <fieldset className="mt-3 space-y-3" disabled={busy}>
      <legend className="font-serif text-base font-bold">{rubric.title}</legend>
      {rubric.criteria.map((row) => (
        <label key={row.id} className="block text-sm font-semibold">
          {row.label}
          <select className="block w-full rounded-lg border bg-white px-2 py-1 mt-1" value={scores[row.id] ?? ''}
            onChange={(event) => {
              const value = event.target.value;
              setScores((previous) => ({ ...previous, [row.id]: value === '' ? undefined : Number(value) }));
            }}>
            <option value="">Choose a score</option>
            {row.levels.map((words, i) => <option key={i} value={i}>{i} · {words}</option>)}
          </select>
        </label>
      ))}
      <div className="flex items-center gap-3">
        <button type="button" disabled={!complete} className="action-primary rounded-lg px-3 py-1 text-sm disabled:opacity-50"
          onClick={() => onSave({ criterion_scores: scores })}>Save rubric scores</button>
        {complete && <output>{total} / {rubric.total_points}</output>}
      </div>
    </fieldset>
  );
}
