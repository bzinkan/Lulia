'use client';

import { useState } from 'react';
import { CATEGORY_LABELS, CATEGORY_ORDER } from '@/lib/gradebook.mjs';
import { columnPreview, optioncDestination, possibleDuplicate } from '@/lib/scoreFile.mjs';

const field = 'mt-1 w-full rounded-lg border border-[var(--border)] bg-white px-2 py-1.5 text-[13px] font-normal disabled:opacity-70';

// Hold the initial disclosure state so entering the first digit of missing points
// does not collapse the controls mid-edit.
function AssignmentDetails({ expanded, children }) {
  const [initiallyOpen] = useState(expanded);
  return <details open={initiallyOpen} className="mt-1">{children}</details>;
}

// Known assignment details stay readable without asking the teacher to map a file.
// Open the controls immediately when the teacher must supply a value or check a duplicate.
export default function ReaderAssignments({ reading, choices, pairs, setChoice }) {
  const fillable = reading.fillable || [];
  return (
    <ul className="mb-4 divide-y divide-[var(--border)]">
      {choices.map(choice => {
        const column = reading.columns.find(item => item.id === choice.id);
        const target = fillable.find(item => item.key === choice.fill);
        const preview = columnPreview(column, choice, pairs);
        const duplicate = possibleDuplicate(reading, choice);
        const category = target?.category || choice.category;
        const needsInput = !choice.title.trim() || !(Number(choice.worth) > 0 && Number(choice.worth) <= 1000)
          || (column.plain && !(Number(choice.outOf) > 0));
        const choose = change => setChoice(choice.id, change);
        return (
          <li key={choice.id} className="py-2.5 text-[13px]">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <label className="flex min-w-0 items-baseline gap-2 font-bold">
                <input type="checkbox" checked={choice.on} onChange={event => choose({ on: event.target.checked })}
                  aria-label={`Import ${column.title}`} />
                <span className="break-words">{column.title}</span>
              </label>
              <span className="text-[var(--text-mid)]">
                {column.date && <>{column.date} · </>}
                {choice.worth && <>{choice.worth} points · </>}
                {category && <>{CATEGORY_LABELS[category]} · </>}
                {preview.scores} {preview.scores === 1 ? 'score' : 'scores'}
              </span>
            </div>
            {choice.on && (
              <div className="ml-5">
                <p className="text-[var(--text-mid)]">
                  {target ? <>Update <strong>{target.title}</strong> · {target.due_date || 'Undated'}</>
                    : <>New assignment{choice.title !== column.title && <> · {choice.title}</>}</>}
                  {preview.over > 0 && <strong className="text-amber-800"> · {preview.over} over full marks</strong>}
                </p>
                {duplicate && <p className="font-bold text-amber-800">
                  Lulia already has an assignment with this name. Check whether to update it or add a new one.
                </p>}
                <AssignmentDetails expanded={needsInput || duplicate}>
                  <summary className="cursor-pointer font-bold text-[var(--coral)]">
                    {needsInput ? 'Check assignment details' : 'Change assignment details'}
                  </summary>
                  <div className="mt-2 grid gap-2 sm:grid-cols-2">
                    <label className="font-bold">Destination for {column.title}
                      <select className={field} value={choice.fill} onChange={event => {
                        const next = fillable.find(item => item.key === event.target.value);
                        choose(optioncDestination(column, next));
                      }}>
                        <option value="">New assignment</option>
                        {fillable.map(item => (
                          <option key={item.key} value={item.key}>
                            {item.imported ? 'Update' : 'Fill'} · {item.title} · {item.due_date || 'Undated'}
                            {item.category && ' · ' + (CATEGORY_LABELS[item.category] || item.category)}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="font-bold">Assignment name
                      <input className={field} disabled={Boolean(target)} maxLength={120} value={choice.title}
                        onChange={event => choose({ title: event.target.value })} />
                    </label>
                    {reading.optionc_export && (
                      <label className="font-bold">Kind of work
                        <select disabled={Boolean(target)} className={field} value={category}
                          onChange={event => choose({ category: event.target.value })}>
                          {CATEGORY_ORDER.map(item => <option key={item} value={item}>{CATEGORY_LABELS[item]}</option>)}
                        </select>
                      </label>
                    )}
                    {column.plain && (
                      <label className="font-bold">Points possible in OptionC
                        <input inputMode="decimal" className={field} value={choice.outOf}
                          onChange={event => choose({ outOf: event.target.value })} />
                      </label>
                    )}
                    <label className="font-bold">Points possible in Lulia
                      <input inputMode="decimal" className={field} disabled={Boolean(target?.review_token && target.points_possible)}
                        value={choice.worth} onChange={event => choose({ worth: event.target.value })} />
                    </label>
                  </div>
                </AssignmentDetails>
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
