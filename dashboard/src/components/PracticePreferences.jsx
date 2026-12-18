'use client';
import { LEVELS } from '@/lib/makeChoices.mjs';

const control = 'mt-1 block w-full min-w-0 rounded-lg border border-[var(--control-border)] bg-white p-2 text-sm font-normal text-stone-900';

export default function PracticePreferences({ pack = false, value = {}, saved, choices, change, disabled, studentSupport }) {
  const level = LEVELS.find(l => l.id === saved?.level) || LEVELS[1];
  const chosen = LEVELS.find(l => l.id === value.level);
  const savedExample = saved?.instructional_supports?.includes('worked_example');
  const summary = [chosen?.label, value.question_count && `${value.question_count} questions`,
    value.worked_example === true ? 'With example' : value.worked_example === false ? 'Skip class example' : null].filter(Boolean);
  return (
    <details className="mt-3 rounded-xl border border-[var(--border)] bg-[var(--cream)] p-3 text-left text-[var(--text-dark)]">
      <summary className="cursor-pointer text-sm font-bold">Adjust this {pack ? 'pack' : 'worksheet'} only
        {summary.length > 0 && <span className="ml-2 text-xs font-normal">{summary.join(' · ')}</span>}
      </summary>
      <fieldset className="mt-2 min-w-0 text-xs leading-relaxed" disabled={disabled}>
        <p>{pack ? 'The level applies to the whole pack. Counts and examples apply to practice worksheets.' :
          'For new practice worksheets. A count in your message takes priority.'} Class defaults stay the same.</p>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          <label className="min-w-0 font-semibold">Level
            <select className={control} value={value.level || ''} onChange={e => change({ ...value, level: e.target.value })}>
              <option value="">Class · {level.label}</option>
              {LEVELS.map(l => <option key={l.id} value={l.id}>{l.label}</option>)}
            </select>
          </label>
          {choices?.length > 0 && <label className="min-w-0 font-semibold">Questions per worksheet
            <select className={control} value={value.question_count || ''} onChange={e => change({ ...value, question_count: Number(e.target.value) })}>
              <option value="">Class{saved?.question_counts?.worksheet ? ` · ${saved.question_counts.worksheet}` : ' default'}</option>
              {choices.map(n => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>}
          {choices?.length > 0 && !studentSupport && <label className="min-w-0 font-semibold sm:col-span-2">Worked example
            <select className={control} value={value.worked_example ?? ''}
              onChange={e => change({ ...value, worked_example: e.target.value === '' ? undefined : e.target.value === 'true' })}>
              <option value="">Class · {savedExample ? 'Show example' : 'Automatic'}</option>
              <option value="true">Model a different problem first</option>
              <option value="false">Skip the class example</option>
            </select>
          </label>}
        </div>
        {studentSupport && <p className="mt-2">Your introduction choice takes priority over the class example.</p>}
        {summary.length > 0 && <button type="button" className="mt-2 py-1 font-bold underline" onClick={() => change({})}>Use class defaults</button>}
      </fieldset>
    </details>
  );
}
