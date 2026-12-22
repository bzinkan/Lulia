'use client';
import { LEVELS } from '@/lib/makeChoices.mjs';
import { answerSpaces, worksheetColumns, worksheetPrintSizes, slideIntros, slideSpaces } from '@/lib/practicePreferences.mjs';

const control = 'mt-1 block w-full min-w-0 rounded-lg border border-[var(--control-border)] bg-white p-2 text-sm font-normal text-stone-900';

export function WorksheetLayoutSelect({ value, onChange, saved, label, options }) {
  return <label className="min-w-0 block font-semibold">{label}
    <select className={control} value={value || ''} onChange={event => onChange(event.target.value)}>
      {saved !== undefined && <option value="">Class · {typeof saved === 'string' && Object.hasOwn(options, saved) ? options[saved] : options.normal}</option>}
      {Object.entries(options).map(([id, text]) => <option key={id} value={id}>{text}</option>)}
    </select>
  </label>;
}

export function SlideSpaceSelect({ value, saved, onChange, only = false }) {
  return <div className="min-w-0">
    <WorksheetLayoutSelect label={only ? 'Answer space for this deck' : 'Student slide answer space'} options={slideSpaces}
      value={value} saved={saved || 'normal'} onChange={onChange} />
    <p className="mt-1 text-xs">Adds room where it fits. Guided math steps stay the same.</p>
  </div>;
}

export default function PracticePreferences({ pack = false, slides = false, value = {}, saved, choices, change, disabled, studentSupport }) {
  const level = LEVELS.find(l => l.id === saved?.level) || LEVELS[1];
  const chosen = LEVELS.find(l => l.id === value.level);
  const savedExample = saved?.instructional_supports?.includes('worked_example');
  const summary = [chosen?.label, value.question_count && `${value.question_count} questions`,
    slides && value.student_slide_intro && `Slides · ${slideIntros[value.student_slide_intro]}`,
    slides && value.student_slide_space && slideSpaces[value.student_slide_space],
    answerSpaces[value.answer_space], worksheetPrintSizes[value.worksheet_print_size], worksheetColumns[value.worksheet_columns],
    value.worked_example === true ? 'With example' : value.worked_example === false ? 'Skip class example' : null].filter(Boolean);
  return (
    <details className="mt-3 rounded-xl border border-[var(--border)] bg-[var(--cream)] p-3 text-left text-[var(--text-dark)]">
      <summary className="cursor-pointer text-sm font-bold">Adjust this {pack ? 'pack' : 'worksheet'} only
        {summary.length > 0 && <span className="ml-2 text-xs font-normal">{summary.join(' · ')}</span>}
      </summary>
      <fieldset className="mt-2 min-w-0 text-xs leading-relaxed" disabled={disabled}>
        <p>{pack ? 'The level applies to the whole pack. Slide choices apply only to student decks. Other choices apply to practice worksheets.' :
          'For new practice worksheets. A count in your message takes priority.'} Class defaults stay the same.</p>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          <label className="min-w-0 font-semibold">Level
            <select className={control} value={value.level || ''} onChange={e => change({ ...value, level: e.target.value })}>
              <option value="">Class · {level.label}</option>
              {LEVELS.map(l => <option key={l.id} value={l.id}>{l.label}</option>)}
            </select>
          </label>
          {slides && <WorksheetLayoutSelect label="Student slide introduction" options={slideIntros}
            value={value.student_slide_intro} saved={saved?.student_slide_intro || 'normal'}
            onChange={student_slide_intro => change({ ...value, student_slide_intro })} />}
          {slides && <SlideSpaceSelect value={value.student_slide_space} saved={saved?.student_slide_space}
            onChange={student_slide_space => change({ ...value, student_slide_space })} />}
          {choices?.length > 0 && <label className="min-w-0 font-semibold">Questions per worksheet
            <select className={control} value={value.question_count || ''} onChange={e => change({ ...value, question_count: Number(e.target.value) })}>
              <option value="">Class{saved?.question_counts?.worksheet ? ` · ${saved.question_counts.worksheet}` : ' default'}</option>
              {choices.map(n => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>}
          {choices?.length > 0 && !studentSupport && <label className="min-w-0 font-semibold">Worked example
            <select className={control} value={value.worked_example ?? ''}
              onChange={e => change({ ...value, worked_example: e.target.value === '' ? undefined : e.target.value === 'true' })}>
              <option value="">Class · {savedExample ? 'Show example' : 'Automatic'}</option>
              <option value="true">Model a different problem first</option>
              <option value="false">Skip the class example</option>
            </select>
          </label>}
          {choices?.length > 0 && <WorksheetLayoutSelect label="Print size" options={worksheetPrintSizes}
            value={value.worksheet_print_size} saved={saved?.worksheet_print_size || 'normal'}
            onChange={worksheet_print_size => change({ ...value, worksheet_print_size })} />}
          {choices?.length > 0 && <WorksheetLayoutSelect label="Question layout" options={worksheetColumns}
            value={value.worksheet_columns} saved={saved?.worksheet_columns || 'normal'}
            onChange={worksheet_columns => change({ ...value, worksheet_columns })} />}
          {choices?.length > 0 && <WorksheetLayoutSelect label="Answer space" options={answerSpaces} value={value.answer_space} saved={saved?.answer_space || 'normal'}
            onChange={answer_space => change({ ...value, answer_space })} />}
        </div>
        {choices?.length > 0 && <p className="mt-2">Automatic layout pairs short questions where they fit. One question per row, larger print or extra writing space can add pages. Writing space applies to open responses.</p>}
        {studentSupport && <p className="mt-2">Your introduction choice takes priority over the class example.</p>}
        {summary.length > 0 && <button type="button" className="mt-2 py-1 font-bold underline" onClick={() => change({})}>Use class defaults</button>}
      </fieldset>
    </details>
  );
}
